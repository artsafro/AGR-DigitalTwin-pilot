"""new-case: local copy-side Ground map preparation for job #2233."""
import shutil


def prepare_map(source, destination, *, replacement_colors=None, max_bytes=3 * 1024**2):
    # Pre-fix control: the archived assembly passes original PNG bytes through unchanged.
    with destination.open('xb') as target, source.open('rb') as stream:
        shutil.copyfileobj(stream, target)
