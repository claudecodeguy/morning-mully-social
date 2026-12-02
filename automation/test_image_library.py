import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import plan
import publish
import image_library


class ImageIntakeTests(unittest.TestCase):
    def write_rows(self, path, fields, rows):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('w', newline='', encoding='utf-8-sig') as stream:
            writer=csv.DictWriter(stream,fieldnames=fields,lineterminator='\n')
            writer.writeheader();writer.writerows(rows)

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        (self.root/'images/memes').mkdir(parents=True)
        (self.root/'images/statistics').mkdir(parents=True)
        (self.root/'data').mkdir(parents=True)
        for folder, filename in [('memes','M001.jpg'),('statistics','S001.jpg')]:
            Image.new('RGB',(1080,1350),(10,120,30)).save(self.root/'images'/folder/filename,'JPEG')
        base={'post_id':'','content_type':'','image_path':'','source_image_filename':'',
              'original_zip_filename':'','title':'','instagram_caption':'','facebook_caption':'',
              'hashtags':'#Golf','alt_text':'Golf image','source_name':'','source_url':'',
              'source_verified_as_supplied':'','approval_status':'APPROVED',
              'publish_status':'UNPUBLISHED','buffer_ig_id':'','buffer_fb_id':'',
              'published_at':'','notes':''}
        meme={**base,'post_id':'M001','content_type':'meme','image_path':'images/memes/M001.jpg',
              'source_image_filename':'M001.jpg','original_zip_filename':'M001.jpg',
              'instagram_caption':'Meme','facebook_caption':'Meme'}
        stat={**base,'post_id':'S001','content_type':'stat','image_path':'images/statistics/S001.jpg',
              'source_image_filename':'S001.jpg','original_zip_filename':'S001.jpg',
              'instagram_caption':'Stat','facebook_caption':'Stat','source_name':'PGA TOUR',
              'source_url':'https://www.pgatour.com/stats','source_verified_as_supplied':'2026-11-13'}
        self.write_rows(self.root/'data/memes.csv',list(base),[meme])
        self.write_rows(self.root/'data/statistics.csv',list(base),[stat])
        af=['post_id','type','source_filename','actual_zip_filename','image_path','width','height',
            'aspect','file_kb','sha256','approval_status']
        audit=[]
        import hashlib
        for row in [meme,stat]:
            raw=(self.root/row['image_path']).read_bytes()
            audit.append({'post_id':row['post_id'],'type':row['content_type'],
                'source_filename':row['source_image_filename'],'actual_zip_filename':row['source_image_filename'],
                'image_path':row['image_path'],'width':1080,'height':1350,'aspect':0.8,
                'file_kb':len(raw)/1024,'sha256':hashlib.sha256(raw).hexdigest(),'approval_status':'APPROVED'})
        self.write_rows(self.root/'data/asset_audit.csv',af,audit)
        self.original_root=plan.ROOT
        self.patch=patch.object(plan,'ROOT',self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.addCleanup(self.temp.cleanup)

    def test_registers_images_and_holds_unsourced_statistics(self):
        Image.new('RGB',(1080,1350),(180,20,20)).save(self.root/'images/memes/new_meme.png','PNG')
        Image.new('RGB',(1080,1350),(30,20,180)).save(self.root/'images/statistics/record.png','PNG')
        result=image_library.sync()
        self.assertEqual(result['memes'],1)
        self.assertEqual(result['statistics'],1)
        meme=next(r for r in plan.rows('memes.csv') if r['post_id']=='M002')
        stat=next(r for r in plan.rows('statistics.csv') if r['post_id']=='S002')
        self.assertEqual(meme['approval_status'],'APPROVED')
        self.assertEqual(meme['publish_status'],'UNPUBLISHED')
        self.assertTrue(plan.eligible(meme))
        self.assertEqual(stat['approval_status'],'APPROVED')
        self.assertEqual(stat['publish_status'],'FACT_CHECK_REQUIRED')
        self.assertFalse(plan.eligible(stat))

    def test_backfills_existing_owner_approval_without_changing_copy(self):
        memes=plan.rows('memes.csv')
        audit=plan.rows('asset_audit.csv')
        memes[0]['approval_status']='NEEDS_REVIEW'
        memes[0]['instagram_caption']='Keep this caption'
        next(row for row in audit if row['post_id']=='M001')['approval_status']='NEEDS_REVIEW'
        self.write_rows(self.root/'data/memes.csv',list(memes[0]),memes)
        self.write_rows(self.root/'data/asset_audit.csv',list(audit[0]),audit)
        image_library.sync()
        row=plan.rows('memes.csv')[0]
        self.assertEqual(row['approval_status'],'APPROVED')
        self.assertEqual(row['instagram_caption'],'Keep this caption')
        self.assertEqual(next(r for r in plan.rows('asset_audit.csv') if r['post_id']=='M001')['approval_status'],'APPROVED')

    def test_quarantines_corrupt_and_duplicate_files(self):
        (self.root/'images/memes/corrupt.jpg').write_bytes(b'not an image')
        original=(self.root/'images/memes/M001.jpg').read_bytes()
        (self.root/'images/memes/duplicate.jpg').write_bytes(original)
        result=image_library.sync()
        self.assertEqual(result['blocked'],2)
        self.assertFalse((self.root/'images/memes/corrupt.jpg').exists())
        self.assertFalse((self.root/'images/memes/duplicate.jpg').exists())
        self.assertEqual(len(plan.rows('memes.csv')),1)

    def test_sync_preserves_negative_review_evidence(self):
        rows = plan.rows('statistics.csv')
        rows[0].update(fact_check_status='CORRECTION_REQUIRED', fact_check_date='2026-12-02',
                       fact_check_note='Graphic contradicts the official result.',
                       fact_check_content_sha256='reviewed-content')
        self.write_rows(self.root/'data/statistics.csv', list(rows[0]), rows)
        image_library.sync()
        actual = plan.rows('statistics.csv')[0]
        self.assertEqual(actual['publish_status'], 'FACT_CHECK_REQUIRED')
        for field in ('fact_check_status', 'fact_check_date', 'fact_check_note',
                      'fact_check_content_sha256'):
            self.assertEqual(actual[field], rows[0][field])

    def test_changed_caption_marks_previous_review_stale_without_erasing_it(self):
        rows = plan.rows('statistics.csv')
        row = rows[0]
        row.update(fact_check_status='VERIFIED', fact_check_date='2026-12-02',
                   fact_check_note='Compared exact claim with official record.')
        row['fact_check_content_sha256'] = plan.statistic_content_sha256(row)
        row['instagram_caption'] = 'A new claim that has not been reviewed'
        self.write_rows(self.root/'data/statistics.csv', list(row), rows)
        image_library.sync()
        actual = plan.rows('statistics.csv')[0]
        self.assertEqual(actual['fact_check_status'], 'STALE_REVIEW')
        self.assertEqual(actual['publish_status'], 'FACT_CHECK_REQUIRED')
        self.assertEqual(actual['fact_check_note'], row['fact_check_note'])
        self.assertEqual(actual['fact_check_date'], row['fact_check_date'])


if __name__ == '__main__':
    unittest.main()
