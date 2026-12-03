"""The standalone monitor must work without renderer dependencies installed."""
import subprocess
import sys
import unittest
from pathlib import Path


class StandaloneWatchdogTests(unittest.TestCase):
    def run_watchdog(self, channels):
        code = f'''
import sys
sys.path.insert(0, {str(Path(__file__).parent)!r})
from unittest.mock import patch
import cloud_newsletter
sys.argv = ['cloud_newsletter.py','--watchdog','--now','2026-12-02T19:00:00-05:00']
with patch.object(cloud_newsletter.newsletter, 'load_history', return_value={{'channels':{channels!r}}}):
    cloud_newsletter.main()
'''
        # -S removes site-packages, matching the dependency-free Actions job.
        return subprocess.run([sys.executable,'-S','-c',code],capture_output=True,text=True)

    def test_confirmed_records_work_without_rendering_dependencies(self):
        result=self.run_watchdog({s:{'status':'sent'} for s in ('instagram','facebook')})
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('both channels sent',result.stdout)

    def test_missing_delivery_still_fails_without_rendering_dependencies(self):
        result=self.run_watchdog({'instagram':{'status':'sent'}})
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Newsletter delivery incomplete',result.stderr)
        self.assertNotIn('ModuleNotFoundError',result.stderr)

    def test_live_monitor_checks_buffer_without_any_write(self):
        code = f'''
import sys, json
sys.path.insert(0, {str(Path(__file__).parent)!r})
from datetime import datetime
from unittest.mock import patch, Mock
import cloud_newsletter as cloud
class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026,12,2,19,tzinfo=cloud.newsletter.TZ)
store=Mock()
store.get.return_value=(json.dumps({{'channels':{{s:{{'status':'sent','buffer_id':s}} for s in ('instagram','facebook')}}}}),None)
api=Mock()
api.posts.return_value=[{{'id':s,'status':'sent'}} for s in ('instagram','facebook')]
sys.argv=['cloud_newsletter.py','--live','--watchdog']
with patch.dict(cloud.os.environ, {{'PUBLISHING_ENABLED':'true','GITHUB_REF':'refs/heads/main'}}), \\
     patch.object(cloud,'datetime',Clock), patch.object(cloud,'Store',return_value=store), \\
     patch.object(cloud.publish,'Buffer',return_value=api):
    cloud.main()
    api.posts.assert_called_once()
    api.create.assert_not_called()
    store.put.assert_not_called()
    api.posts.return_value[-1]['status']='sending'
    try:
        cloud.main()
    except RuntimeError as exc:
        assert 'cannot confirm Buffer delivery' in str(exc)
    else:
        raise AssertionError('Unconfirmed Buffer delivery must fail')
'''
        result=subprocess.run([sys.executable,'-S','-c',code],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
