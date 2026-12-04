"""Execute the actual workflow alert script against an isolated GitHub stub."""
import json
from pathlib import Path
import shutil
import subprocess
import textwrap
import unittest


@unittest.skipUnless(shutil.which('node'), 'Node is required to exercise the Actions script')
class DeliveryAlertTests(unittest.TestCase):
    def run_alert(self, issues, previous=None, healthy=False, unreadable=False):
        workflow=(Path(__file__).resolve().parents[1]/'.github/workflows/video-watchdog.yml').read_text()
        script=textwrap.dedent(workflow.split('          script: |\n',1)[1])
        data={'script':script,'report':{'healthy':healthy,'issues':issues},'unreadable':unreadable,
              'existing':None if previous is None else {'number':9,'title':'Video publishing needs attention',
                                                       'body':'\n'.join('- '+i for i in previous)}}
        harness=r'''
const input=JSON.parse(require('fs').readFileSync(0,'utf8'));
const result={failed:[],created:[],updated:[]};
const github={paginate:async()=>input.existing?[input.existing]:[],rest:{issues:{
listForRepo:()=>{},create:async p=>result.created.push(p),update:async p=>result.updated.push(p)}}};
const core={setFailed:m=>result.failed.push(m),notice:()=>{}};
const context={repo:{owner:'owner',repo:'repo'},serverUrl:'https://example.com',runId:123};
const read={readFileSync:()=>{if(input.unreadable)throw Error('missing report');return JSON.stringify(input.report)}};
const AsyncFunction=Object.getPrototypeOf(async function(){}).constructor;
new AsyncFunction('require','github','context','core',input.script)(()=>read,github,context,core)
 .then(()=>process.stdout.write(JSON.stringify(result))).catch(e=>{console.error(e);process.exit(1)});
'''
        run=subprocess.run(['node','-e',harness],input=json.dumps(data),capture_output=True,text=True)
        self.assertEqual(run.returncode,0,run.stderr)
        return json.loads(run.stdout)

    def test_unchanged_alert_does_not_send_another_failure(self):
        result=self.run_alert(['PARTIAL: V067/instagram'],['PARTIAL: V067/instagram'])
        self.assertEqual(result['failed'],[])
        self.assertEqual(result['updated'],[])

    def test_partial_recovery_updates_alert_without_failure_email(self):
        result=self.run_alert(['PARTIAL: V068/instagram'],['PARTIAL: V067/instagram','PARTIAL: V068/instagram'])
        self.assertEqual(result['failed'],[])
        self.assertEqual(len(result['updated']),1)

    def test_new_or_worse_issues_still_fail(self):
        for previous in (None,['PARTIAL: V067/instagram']):
            with self.subTest(previous=previous):
                self.assertTrue(self.run_alert(['PARTIAL: V068/instagram'],previous)['failed'])

    def test_missing_report_is_always_a_real_failure(self):
        self.assertTrue(self.run_alert([],[],unreadable=True)['failed'])

    def test_healthy_report_closes_the_alert(self):
        result=self.run_alert([],['PARTIAL: V067/instagram'],healthy=True)
        self.assertEqual(result['failed'],[])
        self.assertEqual(result['updated'][0]['state'],'closed')
