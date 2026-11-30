#!/usr/bin/env python3
"""Loopback-only preview: override built JS, serve other files from filtered dist."""
import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT=Path(__file__).resolve().parents[1]

class Preview(SimpleHTTPRequestHandler):
    def translate_path(self,path):
        parts=Path(unquote(urlsplit(path).path)).parts[1:]
        if any(x.startswith('.') for x in parts):return '/dev/null/missing'
        if self.server.exterior_assets and len(parts)==3 and parts[:2]==('visual','outside') and Path(parts[-1]).suffix=='.webp':
            p=(self.server.exterior_assets/parts[-1]).resolve()
            if p.is_relative_to(self.server.exterior_assets) and p.is_file():return str(p)
        # Serve only the generated preview JS. No maps, scripts or source files.
        if parts and parts[0]=='assets' and Path(*parts).suffix=='.js':
            base=self.server.assets
            p=base.joinpath(*parts[1:]).resolve()
            return str(p) if p.is_relative_to(base) and p.suffix=='.js' else '/dev/null/missing'
        base=self.server.public_root;p=base.joinpath(*parts).resolve()
        allowed={'.html','.js','.css','.json','.webp','.png','.jpg','.jpeg','.svg','.glb','.woff2','.txt','.spz','.splat','.ply','.ksplat'}
        return str(p) if p.is_relative_to(base) and (p.is_dir() or p.suffix in allowed) else '/dev/null/missing'
    def list_directory(self,path):
        self.send_error(404);return None
    def log_message(self,*args):pass
    def end_headers(self):
        self.send_header('Cache-Control','no-store');super().end_headers()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--assets',type=Path,required=True);p.add_argument('--port',type=int,default=4180);p.add_argument('--staged-public',action='store_true');p.add_argument('--exterior-assets',type=Path);a=p.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',a.port),Preview);server.assets=a.assets.resolve(strict=True)
    server.exterior_assets=a.exterior_assets.resolve(strict=True) if a.exterior_assets else None
    if server.exterior_assets and not server.exterior_assets.is_relative_to(ROOT/'data/experiments'):raise ValueError('Private experiment assets required')
    server.public_root=(ROOT/('viewer/public' if a.staged_public else 'viewer/dist')).resolve(strict=True)
    print(f'Private visual preview on loopback {a.port}',flush=True);server.serve_forever()
