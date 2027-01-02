import unittest
from datetime import datetime, timedelta
from unittest.mock import patch
import publisher as p

NOW = datetime(2027, 1, 2, 12, 0, tzinfo=p.TZ)
DUE = NOW.replace(hour=14)
ROOT = "https://claudecodeguy.github.io/morning-mully-social/"
RAW = "https://raw.githubusercontent.com/claudecodeguy/morning-mully-social/abc/"
FB = p.CHANNELS["facebook"]


def asset(name, kind="VideoAsset"):
    return {"__typename": kind, "source": ROOT + name}


def post(id, a, when=NOW - timedelta(hours=1), story=False, metric=1, service="facebook", status="sent"):
    return {"id": id, "channelId": p.CHANNELS[service], "dueAt": p.stamp(when), "status": status,
            "text": "" if story else "Approved published content", "metadata": {"type": "story" if story else "reel"},
            "shareMode": "customScheduled", "assets": [a],
            "metrics": [{"type": "impressions", "value": metric}, {"type": "views", "value": metric}]}


class Fake:
    def __init__(self, outcomes=None):
        self.creates = []
        self.outcomes = list(outcomes or [])
    def create(self, payload):
        self.creates.append(payload)
        if self.outcomes:
            x = self.outcomes.pop(0)
            if isinstance(x, Exception):
                raise x
        service = next(s for s,v in p.CHANNELS.items() if v == payload["channelId"])
        kind, item = next(iter(payload["assets"][0].items()))
        return post("new-" + str(len(self.creates)), {"source": item["url"], "__typename": "VideoAsset" if kind == "video" else "ImageAsset"},
                    p.instant(payload["dueAt"]), story=True, service=service, status="scheduled")


class PublisherTests(unittest.TestCase):
    def test_future_slots_only_and_toronto(self):
        self.assertEqual(p.upcoming(NOW), [DUE])
        self.assertEqual(p.upcoming(NOW.replace(hour=18)), [NOW.replace(hour=19), NOW.replace(hour=20)])
        self.assertEqual(p.upcoming(NOW.replace(hour=20, minute=1)), [])
        self.assertEqual(p.stamp(DUE), "2027-01-02T19:00:00Z")

    def test_duplicate_path_and_filename(self):
        self.assertTrue(p.keys(ROOT + "videos/My%20Reel.mp4?a=1") & p.keys(RAW + "videos/my reel.mp4"))
        self.assertTrue(p.keys(ROOT + "x/My.mp4") & p.keys(RAW + "y/my.mp4"))
        self.assertFalse(p.keys(ROOT + "x/one.mp4") & p.keys(ROOT + "x/two.mp4"))

    def test_rank_and_story_filter(self):
        posts = [post("hot", asset("videos/hot.mp4"), metric=600),
                 post("cool", asset("videos/cool.mp4"), metric=40),
                 post("used", asset("videos/hot.mp4"), story=True, metric=10000)]
        used = p.keys(posts[-1]["assets"][0]["source"])
        self.assertEqual(p.choose(posts, used, "facebook", 14)[0][0]["id"], "cool")

    def test_newsletter_final_slide_only(self):
        a = asset("assets/newsletters/carousel-2027-01-01-slide6.png", "ImageAsset")
        old = post("newsletter", a)
        old["assets"].insert(0, asset("assets/newsletters/carousel-2027-01-01-slide1.png", "ImageAsset"))
        self.assertEqual(p.choose([old,post("reel",asset("videos/reel.mp4"))],set(),"facebook",20)[0][1],a)
        self.assertEqual(p.choose([post("reel",asset("videos/reel.mp4"))],set(),"facebook",20),[])

    def test_actual_scheduling_and_duplicate_on_second_run(self):
        l, api = p.Ledger(), Fake()
        posts = [post("source",asset("videos/one.mp4"))]
        self.assertFalse(p.schedule_channel(api,l,"facebook",posts,NOW,True))
        self.assertEqual(api.creates[0]["metadata"], {"facebook":{"type":"story"}})
        self.assertEqual(api.creates[0]["dueAt"], p.stamp(DUE))
        self.assertFalse(p.schedule_channel(api,l,"facebook",posts,NOW,True))
        self.assertEqual(len(api.creates),1)

    def test_manual_story_same_slot_and_daily_limit(self):
        for existing in ([post("manual",asset("videos/manual.mp4"),DUE,story=True,status="scheduled")],
                         [post(str(i),asset(f"videos/{i}.mp4"),NOW.replace(hour=8)+timedelta(minutes=i),story=True) for i in range(5)]):
            api = Fake()
            p.schedule_channel(api,p.Ledger(),"facebook",existing + [post("source",asset("videos/one.mp4"))],NOW,True)
            self.assertFalse(api.creates)

    def test_uncertain_mutation_is_not_retried(self):
        l, api = p.Ledger(), Fake([RuntimeError("timeout")])
        posts = [post("source",asset("videos/one.mp4"))]
        self.assertTrue(p.schedule_channel(api,l,"facebook",posts,NOW,True))
        self.assertEqual(l.entries[p.slot_key("facebook",DUE)]["status"],"pending")
        self.assertTrue(p.schedule_channel(api,l,"facebook",posts,NOW,True))
        self.assertEqual(len(api.creates),1)
        posts.append(post("actual",asset("videos/one.mp4"),DUE,story=True,status="scheduled"))
        p.schedule_channel(api,l,"facebook",posts,NOW,True)
        self.assertEqual(l.entries[p.slot_key("facebook",DUE)]["id"],"actual")
        self.assertEqual(len(api.creates),1)

    def test_explicit_rejection_tries_alternate(self):
        l, api = p.Ledger(), Fake([p.Rejected("asset unavailable")])
        posts = [post("one",asset("videos/one.mp4"),metric=9),
                 post("two",asset("videos/two.mp4"),metric=2)]
        p.schedule_channel(api,l,"facebook",posts,NOW,True)
        self.assertEqual(len(api.creates),2)
        self.assertEqual(l.entries[p.slot_key("facebook",DUE)]["status"],"scheduled")
        self.assertTrue(api.creates[1]["assets"][0]["video"]["url"].endswith("two.mp4"))

    def test_channel_failure_does_not_block_other_channel(self):
        class API(Fake):
            def channels(self):
                return [{"id": cid,"service": service} for service,cid in p.CHANNELS.items()]
            def posts(self,cid,*args,**kwargs):
                if cid == FB:
                    raise RuntimeError("read failed")
                return [post("ig",asset("videos/one.mp4"),service="instagram")]
        api = API()
        self.assertEqual(p.run(api,p.Ledger(),NOW,True),1)
        self.assertEqual(len(api.creates),1)
        self.assertEqual(api.creates[0]["metadata"]["instagram"],{"type":"story","shouldShareToFeed":False})

    def test_preview_cannot_create(self):
        api = Fake()
        p.schedule_channel(api,p.Ledger(),"facebook",[post("source",asset("videos/one.mp4"))],NOW,False)
        self.assertFalse(api.creates)

    def test_approved_sources(self):
        self.assertTrue(p.approved(ROOT+"x.mp4"))
        self.assertTrue(p.approved(RAW+"x.mp4"))
        self.assertTrue(p.approved("https://buffer-media-uploads.s3.amazonaws.com/"+p.ORG+"/file"))
        self.assertFalse(p.approved("https://example.org/x.mp4"))
        self.assertFalse(p.approved("https://buffer-media-uploads.s3.amazonaws.com/another-org/file"))

if __name__ == "__main__":
    unittest.main()
