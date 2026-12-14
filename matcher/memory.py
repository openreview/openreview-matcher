import resource
import sys

import psutil

GIB = 2**30
# getrusage reports the peak in bytes on macOS and in KiB on Linux.
MAXRSS_UNIT = 1 if sys.platform == "darwin" else 1024


def log_memory(logger, stage):
    """Logs the current and peak memory of this process, which runs one job."""
    current = psutil.Process().memory_info().rss
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * MAXRSS_UNIT
    logger.info(
        "Memory after {}: {:.2f} GiB, peak {:.2f} GiB".format(
            stage, current / GIB, peak / GIB
        )
    )
