import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('factory_status',Path(__file__).parents[2]/'scripts/factory_status/collect.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class StatusTests(unittest.TestCase):
    def test_flow_summary_preserves_retry_failure_and_finished_warnings(self):
        result=module.flow_summary({'flow':'papers','runs':[{'id':'today','status':'Running','step':0,'steps':[
            {'name':'build','last_error':'provider refused','next_try':123,'attempts':[{'number':2,'failure':'quota'}]}]}]})
        self.assertEqual(result['counts'],{'Running':1})
        self.assertEqual(result['runs'][0]['error'],'provider refused')
        self.assertEqual(result['runs'][0]['attempt'][0]['failure'],'quota')

    def test_partial_failures_are_visible_and_do_not_drop_other_workflows(self):
        config={'unit_patterns':[],'flow_states':[],'bugs_status':'absent','models_state':'absent'}
        with patch.object(module,'resources',return_value={}),patch.object(module,'units',return_value=[]),patch.object(module,'api',return_value={'runs':[]}):
            result=module.collect(config)
        self.assertEqual(len(result['errors']),2)
        self.assertIsNone(result['bugs'])
        self.assertEqual(result['site'],{'runs':[]})

    def test_changed_snapshot_and_removed_reports_are_visible(self):
        with tempfile.TemporaryDirectory() as raw:
            root=Path(raw)
            for name,obj in {
                'status.json':{'halted':'lost'},
                'state.json':{'snapshot':{'id':'snap','digest':'new'},'triaged_digest':'old','bugs':[
                    {'id':'b1','title':'gone','cells':['b1'],'status':'Queued'},
                    {'id':'b2','title':'present','cells':['b2'],'status':'Queued'}]},
                'snap.json':{'cells':[{'id':'b2'}]},'models.json':{},
            }.items():(root/name).write_text(json.dumps(obj))
            config={'unit_patterns':[],'flow_states':[],'bugs_status':root/'status.json','bugs_state':root/'state.json','models_state':root/'models.json','snapshots':root}
            with patch.object(module,'resources',return_value={}),patch.object(module,'units',return_value=[]),patch.object(module,'api',return_value={'runs':[]}):
                result=module.collect(config)
            self.assertEqual(result['errors'],[])
            self.assertTrue(result['bugs']['needs_triage'])
            self.assertEqual([b['id'] for b in result['bugs']['absent_from_latest_pad']],['b1'])
            module.publish(root/'out/status.json',result)
            self.assertEqual(json.loads((root/'out/status.json').read_text()),result)
            self.assertEqual((root/'out/status.json').stat().st_mode&0o777,0o644)

if __name__=='__main__':unittest.main()
