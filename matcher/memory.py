import sys

import psutil

try:
    import resource
except ImportError:  # Windows
    resource = None

GIB = 2**30
# getrusage reports the peak in bytes on macOS and in KiB on Linux.
MAXRSS_UNIT = 1 if sys.platform == "darwin" else 1024


def peak_memory():
    """Returns the most memory this process has used, in bytes."""
    if resource is None:
        return psutil.Process().memory_info().peak_wset
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * MAXRSS_UNIT


def log_memory(logger, stage):
    """Logs the current and peak memory of this process, which runs one job."""
    current = psutil.Process().memory_info().rss
    logger.info(
        "Memory after {}: {:.2f} GiB, peak {:.2f} GiB".format(
            stage, current / GIB, peak_memory() / GIB
        )
    )
