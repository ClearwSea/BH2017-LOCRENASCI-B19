"""Apply the x86 UI layers to the audited batch-six library."""
from pathlib import Path
from . import x86_ui_reward, x86_ui_gallery, x86_ui_posters


def apply(native, zig):
    path = Path(native)
    patched = x86_ui_gallery.apply(x86_ui_reward.apply(path.read_bytes()))
    patched = x86_ui_posters.apply(patched, zig, path.parent)
    path.write_bytes(patched)
    return {'native_sha256': x86_ui_posters.OUTPUT_SHA256,
            'native_bytes': len(patched),
            'reward_dialog': 'patched; runtime acceptance pending',
            'gallery': 'patched; runtime acceptance pending',
            'supply_posters': 'patched; runtime acceptance pending'}
