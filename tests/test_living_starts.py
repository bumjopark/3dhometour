import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from living_starts import changes

class LivingStartBoundaryTests(unittest.TestCase):
    def test_rejects_nonliving_and_geometry_changes(self):
        before={'start':{},'rooms':[{'id':'l','name':'거실','autoKind':'living','spawn':[0,0]}, {'id':'b','name':'침실','autoKind':'bedroom','spawn':[1,1]}]}
        after=copy.deepcopy(before);after['rooms'][0]['spawn']=[2,2];after['start']={'x':2,'z':2}
        self.assertEqual(len(changes(before,after)),1)
        for edit in [lambda h:h['rooms'][1].update(yaw=1),lambda h:h['rooms'][0].update(bounds=[0,0,2,2])]:
            changed=copy.deepcopy(after);edit(changed)
            with self.assertRaises(ValueError):changes(before,changed)

    def test_strict_fallback_and_no_window(self):
        script="""
import fs from 'node:fs';
import {applyLivingStarts} from './scripts/bake_living_starts.mjs';
const load=id=>JSON.parse(fs.readFileSync('viewer/public/homes/'+id+'.json'));
const strict=load('cheongjugreenity84a-full-auto-v4'),a=applyLivingStarts(strict);
const fallback=load('ujeonghanyang84-full-auto-v2'),b=applyLivingStarts(fallback);
const no=load('ujeonghanyang84-full-auto-v2');no.meshInterior.fixtures=no.meshInterior.fixtures.filter(f=>!['window','living-window'].includes(f.type));const old=JSON.stringify(no),c=applyLivingStarts(no);
const floor=load('ujeonghanyang84-full-auto-v2'),oldFloor=JSON.stringify(floor),d=applyLivingStarts(floor,{policy:{fallback_minimum_clearance:8,fallback_clearance_slack:.3}});
console.log(JSON.stringify({a,b,c,d,held:old===JSON.stringify(no),floorHeld:oldFloor===JSON.stringify(floor)}));
"""
        p=subprocess.run(['scripts/with-node.sh','node','--input-type=module','-e',script],text=True,capture_output=True,check=True)
        result=json.loads(p.stdout)
        self.assertEqual(result['a'][0]['rule'],'3m')
        self.assertGreaterEqual(result['a'][0]['clearance'],3)
        self.assertEqual(result['b'][0]['rule'],'fallback')
        self.assertGreaterEqual(result['b'][0]['clearance'],2)
        self.assertTrue(result['held']);self.assertTrue(result['floorHeld'])
        self.assertEqual(result['c'][0]['rule'],'maintain');self.assertEqual(result['d'][0]['rule'],'maintain')
