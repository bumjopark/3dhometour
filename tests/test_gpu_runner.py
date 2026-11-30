import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import gpu_runner
from roomtour_settings import batch_options, load_gpu, nonnegative_gpu


class GpuDispatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.config = self.base/'settings.env'
        self.workspace = self.base/'workspace'
        self.values = {'ROOMTOUR_GPU_MODE':'local', 'ROOMTOUR_GPU_ROOT':str(self.workspace),
                       'ROOMTOUR_GPU_PYTHON':sys.executable}
        self.stage = self.base/'input'
        self.stage.mkdir()
        (self.stage/'job.json').write_text('{"id":"fixture-1","kind":"fixture"}')
        self.dest = self.base/'output'

    def test_file_then_environment_and_conditional_requirements(self):
        with self.assertRaisesRegex(ValueError, 'ROOMTOUR_GPU_MODE.*ROOMTOUR_GPU_ROOT.*ROOMTOUR_GPU_PYTHON'):
            load_gpu(self.config, {})
        self.config.write_text('\n'.join(k+'='+v for k,v in self.values.items())+'\nROOMTOUR_GPU_DEVICES=3,4\n')
        self.assertEqual(load_gpu(self.config, {}).devices, (3,4))
        self.assertEqual(load_gpu(self.config, {'ROOMTOUR_GPU_DEVICES':'8'}).devices, (8,))
        with self.assertRaisesRegex(ValueError, 'ROOMTOUR_GPU_SSH_HOST'):
            load_gpu(self.config, {'ROOMTOUR_GPU_MODE':'ssh'})
        with self.assertRaisesRegex(ValueError, '^Invalid ROOMTOUR_GPU_DEVICES$'):
            load_gpu(self.config, {'ROOMTOUR_GPU_DEVICES':'private-invalid-text'})
        for value in ('-1','3.4',''):
            with self.assertRaises(ValueError):
                nonnegative_gpu(value)

    def test_lane_devices_and_optional_cpu_limits_without_transport(self):
        self.assertEqual(batch_options(3,self.config,{}), ([],0))
        values={'ROOMTOUR_GPU_DEVICES':'2,7','ROOMTOUR_CPUS':'4-5','ROOMTOUR_NICE':'6'}
        self.assertEqual(batch_options(3,self.config,values), (['taskset','-c','4-5','nice','-n','6'],7))

    def test_local_result_and_stale_job_refusal(self):
        (self.stage/'worker.py').write_text(
            'import json,sys\nfrom pathlib import Path\n'
            'root=Path(sys.argv[2]); name=sys.argv[3]\n'
            'stage=root/"jobs/inbox"/name; job=json.loads((stage/"job.json").read_text())\n'
            'out=root/"jobs/outbox"/name; stage.rename(out)\n'
            '(out/"result.json").write_text(json.dumps({"id":name,"device":job["gpu"]}))\n')
        cfg=load_gpu(self.config,dict(self.values,ROOMTOUR_GPU_DEVICES='4,8'))
        with patch.object(gpu_runner,'load_gpu',return_value=cfg):
            dest=gpu_runner.submit_job(self.stage,'fixture-1',self.dest,gpu_runner.OCR_LIMITS)
            self.assertEqual(json.loads((dest/'result.json').read_text()),{'id':'fixture-1','device':4})
            self.assertTrue((self.workspace/'locks').is_dir())
            self.assertTrue((self.workspace/'jobs/running').is_dir())
            with self.assertRaises(FileExistsError):
                gpu_runner.submit_job(self.stage,'fixture-1',self.base/'other',gpu_runner.OCR_LIMITS)

    def test_ssh_commands_and_result_from_new_job(self):
        cfg=load_gpu(self.config,dict(self.values,ROOMTOUR_GPU_MODE='ssh',ROOMTOUR_GPU_SSH_HOST='test-worker',
                                      ROOMTOUR_GPU_ROOT='/srv/test space',ROOMTOUR_GPU_PYTHON='/opt/test/bin/python',
                                      ROOMTOUR_GPU_SSH_CONFIG='test config'))
        (self.stage/'worker.py').touch()
        seen=[]
        def fake(argv, **kwargs):
            seen.append(argv)
            if argv[0]=='rsync' and argv[-2].startswith('test-worker:'):
                (Path(argv[-1])/'result.json').write_text('{"id":"fixture-1"}')
            return subprocess.CompletedProcess(argv,0,stdout=b'2169\n' if argv[-1]=='id -u' else b'')
        with patch.object(gpu_runner,'load_gpu',return_value=cfg),patch.object(gpu_runner,'_run',side_effect=fake):
            gpu_runner.submit_job(self.stage,'fixture-1',self.dest,gpu_runner.SCAN_LIMITS,gpu=6,exclude_dirs=('videos',))
        ssh=['ssh','-F',str(self.base/'test config'),'test-worker']
        self.assertEqual(seen[0],ssh+['id -u'])
        self.assertIn("mkdir -- '/srv/test space/jobs/inbox/fixture-1'",seen[1][-1])
        self.assertEqual(seen[2],['rsync','-a','--protect-args','-e',shlex.join(ssh[:-1]),str(self.stage)+'/',
                                  'test-worker:/srv/test space/jobs/inbox/fixture-1/'])
        self.assertEqual(shlex.split(seen[3][-1]),['env','XDG_RUNTIME_DIR=/run/user/2169','systemd-run','--user','--unit=fixture-1',
                         '--property=Nice=10','--property=CPUQuota=200%','--property=MemoryMax=12G','--property=RuntimeMaxSec=7200',
                         'env','-C','/srv/test space','HOME=/srv/test space','XDG_CACHE_HOME=/srv/test space/.cache',
                         'TMPDIR=/srv/test space/jobs/running','CUDA_CACHE_DISABLE=1','PYTHONDONTWRITEBYTECODE=1',
                         '/opt/test/bin/python','/srv/test space/jobs/inbox/fixture-1/worker.py','--root','/srv/test space','fixture-1'])
        self.assertEqual(seen[4],ssh+[shlex.join(['test','-f','/srv/test space/jobs/outbox/fixture-1/result.json'])])
        self.assertIn('--exclude',seen[5])
        self.assertEqual(json.loads((self.stage/'job.json').read_text())['gpu'],6)


if __name__=='__main__':
    unittest.main()
