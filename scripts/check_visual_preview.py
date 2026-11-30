#!/usr/bin/env python3
"""Keep a private loopback preview alive for exactly one bounded browser check."""
import argparse,json,os,signal,socket,subprocess,sys,time
from pathlib import Path
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parents[1]

def run(config,assets,output,seconds,check='visual'):
    origin=urlparse(json.loads(config.read_text())['local_origin'])
    if origin.hostname!='127.0.0.1' or origin.scheme!='http':raise ValueError('Loopback preview only')
    # Fail rather than attach to or terminate an unrelated listener.
    with socket.socket() as probe:
        # A just-closed preview leaves TIME_WAIT connections. Reuse permits
        # that state; an existing listening socket still refuses this bind.
        probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        probe.bind(('127.0.0.1',origin.port))
    server_args=[sys.executable,str(ROOT/'scripts/serve_visual_preview.py'),'--assets',str(assets),'--port',str(origin.port)]
    if json.loads(config.read_text()).get('staged_public'):server_args.append('--staged-public')
    if json.loads(config.read_text()).get('exterior_assets'):server_args.extend(['--exterior-assets',json.loads(config.read_text())['exterior_assets']])
    server=subprocess.Popen(server_args,cwd=ROOT)
    child=None
    def terminate(signum,frame):raise SystemExit(128+signum)
    signal.signal(signal.SIGTERM,terminate)
    try:
        for _ in range(50):
            if server.poll() is not None:raise RuntimeError('Preview exited before readiness')
            try:
                with socket.create_connection(('127.0.0.1',origin.port),timeout=.2):break
            except OSError:time.sleep(.1)
        else:raise RuntimeError('Preview did not become ready')
        script={'visual':'check_visual_options.py','auto-lens':'check_auto_lens.py','window-walk':'check_window_walks.py'}[check]
        child=subprocess.Popen([sys.executable,str(ROOT/'scripts'/script),'--config',str(config),'--output',str(output)],cwd=ROOT,start_new_session=True)
        return child.wait(timeout=seconds)
    finally:
        if child and child.poll() is None:
            os.killpg(child.pid,signal.SIGTERM);child.wait(timeout=15)
        server.terminate();server.wait(timeout=15)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);p.add_argument('--assets',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--seconds',type=int,default=650);p.add_argument('--check',choices=['visual','auto-lens','window-walk'],default='visual');a=p.parse_args();raise SystemExit(run(a.config,a.assets,a.output,a.seconds,a.check))
