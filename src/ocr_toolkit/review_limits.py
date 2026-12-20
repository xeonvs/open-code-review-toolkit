"""Toolkit-owned limits for preview, local recovery and replay.

Keep the cost of checking excluded rows independent of selected work. See
docs/review-limits.md for consequences and the operator recovery procedure.
"""

from typing import Final

MAX_PREVIEW_BYTES: Final = 2_000_000
MAX_PREVIEW_ROWS: Final = 512
MAX_PREVIEW_PATH_CHARS: Final = 512
MAX_FILES: Final = 512  # Selected identities and the groups formed from them.
EXCLUSION_ARGUMENT_BYTES: Final = 32_000

MAX_STATE_BYTES: Final = 2_000_000
MAX_CONTINUATION_BYTES: Final = 2_000_000
MAX_FINDINGS: Final = 512
MAX_FINDING_TEXT: Final = 24_000
MAX_GROUP_MEMBERS: Final = 256
MAX_REPLAY_PATHS: Final = 256
MAX_GROUP_REPLAYS: Final = 32
MAX_REPLAY_ARGUMENT_BYTES: Final = 2_048
