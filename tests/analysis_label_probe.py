"""Model CI serialization and counted dispatch around the production channel."""

from ocr_toolkit.posting.analysis import Revision, Unconfirmed
from ocr_toolkit.posting.gitlab import fetch_posting_identity


def investigate(config, head, *, job, mode, dispatch, primary=True, include=True):
    """Use a prequalified revision and a controlled primary delivery outcome."""
    if not include:
        return "ordinary"
    user, _ = fetch_posting_identity(config.server_url, config.api_token, config.auth_header)
    if user != config.current_user_id:
        raise Unconfirmed()
    revision = Revision(config, head, 5, "b" * 40, job, lambda: None)
    channel = revision.open(label=True)
    if channel is None:
        return "ordinary"
    if channel.recovering():
        records = channel.records()
        reservation = records.attempt.id if records.attempt else None
        text = records.draft.text.partition("\n")[2] if records.draft else "interrupted"
    else:
        reservation = channel.reserve()
        text = dispatch(channel.event)
    delivery = channel.stage(text, reservation=reservation, draft=mode == "draft")
    if not primary:
        raise Unconfirmed()
    note = delivery.publish()
    delivery.consume(note)
    return "consumed"
