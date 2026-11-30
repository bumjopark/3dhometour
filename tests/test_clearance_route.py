"""A narrow real doorway must remain passable without weakening collisions."""
import json,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

class ClearanceRouteTests(unittest.TestCase):
    def test_preferred_clearance_preserves_a_narrow_door_and_buffers_long_legs(self):
        home=json.loads((ROOT/'viewer/public/homes/demo.json').read_text())
        home.update(id='route-fixture',start={'x':2,'z':2,'yaw':0},exclusions=[])
        home['walls']=home['walls'][:4]+[{'id':'partition-'+str(i),'from':[5,a],'to':[5,b],'thickness':.16,'height':2.7} for i,(a,b) in enumerate([(0,3.7),(4.3,8)])]
        home['rooms']=[dict(id='a',name='A',bounds=[0,0,5,8],spawn=[2,2],color='#ffffff',evidence='synthetic'),dict(id='b',name='B',bounds=[5,0,10,8],spawn=[8,6],color='#ffffff',evidence='synthetic')]
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'home.json';path.write_text(json.dumps(home));out=Path(td)/'route.json'
            subprocess.run(['node',str(ROOT/'scripts/check_furnishing_navigation.mjs'),str(path),str(out),'--prefer-clearance','.34'],check=True,capture_output=True,text=True,cwd=ROOT)
            report=json.loads(out.read_text());self.assertTrue(report['passed']);self.assertEqual(report['cameraRadius'],.22)
            # Replay every leg through the exact production swept collider.
            code='''import{readFileSync}from'node:fs';import{canOccupy,moveWithCollisions}from'./viewer/src/navigation.js';
const h=JSON.parse(readFileSync(process.argv[1])),r=JSON.parse(readFileSync(process.argv[2]));let narrow=0,long=0;
for(const walk of r.walks)for(let i=1;i<walk.path.length;i++){const a=walk.path[i-1],b=walk.path[i],d=Math.hypot(b.x-a.x,b.z-a.z),p=moveWithCollisions(a,{x:b.x-a.x,z:b.z-a.z},h,.22);if(Math.hypot(p.x-b.x,p.z-b.z)>1e-6)throw Error('Collision');if(d>.5){long++;const q=moveWithCollisions(a,{x:b.x-a.x,z:b.z-a.z},h,.34);if(!canOccupy(a,h,.34)||!canOccupy(b,h,.34)||Math.hypot(q.x-b.x,q.z-b.z)>1e-6)throw Error('Unbuffered long shortcut');}else if(!canOccupy(a,h,.34)||!canOccupy(b,h,.34))narrow++;}console.log(JSON.stringify({narrow,long}));'''
            replay=json.loads(subprocess.check_output(['node','--input-type=module','-e',code,str(path),str(out)],text=True,cwd=ROOT))
            self.assertGreater(replay['narrow'],0);self.assertGreater(replay['long'],0)
