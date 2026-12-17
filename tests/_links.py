"""Link a directory into a test sandbox on any OS.

Windows only lets privileged users (or Developer Mode) create symlinks, but any
user may create a directory junction, which behaves the same for these tests.
"""
import os


def link_dir(src, dst):
    """Make ``dst`` point at the existing directory ``src``."""
    try:
        os.symlink(src, dst, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            raise
        import _winapi
        _winapi.CreateJunction(str(src), str(dst))
