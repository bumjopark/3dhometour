import sys,unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from exterior_panorama import load_cached_pretrained

class CachedModelLoadingTests(unittest.TestCase):
    def test_cached_pinned_weights_do_not_trigger_network_lookup(self):
        loader=Mock();result=load_cached_pretrained(loader,'example/model',revision='fixed-revision')
        loader.from_pretrained.assert_called_once_with('example/model',local_files_only=True,revision='fixed-revision')
        self.assertIs(result,loader.from_pretrained.return_value)
    def test_missing_cache_download_keeps_the_exact_requested_revision(self):
        loader=Mock();loader.from_pretrained.side_effect=[OSError('not cached'),'model']
        self.assertEqual(load_cached_pretrained(loader,'example/model',revision='fixed-revision'),'model')
        self.assertEqual([c.kwargs for c in loader.from_pretrained.call_args_list],[dict(local_files_only=True,revision='fixed-revision'),dict(local_files_only=False,revision='fixed-revision')])
