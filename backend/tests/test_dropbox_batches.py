"""Dropbox batch moves and deletes with the SDK's own result types (only the network is replaced). The first
version called is_failed() on a move batch's status, which has none, and failed a real publish (2026-12-01)."""
import dropbox.files as F

from app.distill import dropbox_io as D


class _Dbx:
    def __init__(self):
        self.polls = 0

    def files_move_batch_v2(self, entries, autorename=False, allow_ownership_transfer=False):
        self.moves = [(e.from_path, e.to_path) for e in entries]
        return F.RelocationBatchV2Launch.async_job_id("job-move")

    def files_move_batch_check_v2(self, job):
        self.polls += 1
        if self.polls < 2:
            return F.RelocationBatchV2JobStatus("in_progress")
        ok = F.RelocationBatchResultEntry.success(F.FileMetadata(name="a.md", id="id:a", path_display="/kb/a.md"))
        bad = F.RelocationBatchResultEntry.failure(F.RelocationBatchErrorEntry.too_many_write_operations)
        return F.RelocationBatchV2JobStatus.complete(F.RelocationBatchV2Result(entries=[ok, bad]))

    def files_delete_batch(self, entries):
        return F.DeleteBatchLaunch.async_job_id("job-del")

    def files_delete_batch_check(self, job):
        ok = F.DeleteBatchResultEntry.success(F.DeleteBatchResultData(metadata=F.FileMetadata(name="x", id="id:x")))
        return F.DeleteBatchJobStatus.complete(F.DeleteBatchResult(entries=[ok]))


def _writer(monkeypatch):
    w = D.SafeWriter.__new__(D.SafeWriter)
    w.dbx, w.roots, w.forbidden, w.written = _Dbx(), ["/kb", "/staging"], [], []
    monkeypatch.setattr(D.time if hasattr(D, "time") else __import__("time"), "sleep", lambda s: None)
    return w


def test_a_move_batch_waits_while_in_progress_and_reports_the_entries_it_refused(monkeypatch):
    import time
    monkeypatch.setattr(time, "sleep", lambda s: None)
    w = _writer(monkeypatch)
    failed = w.move_many([("/staging/a.md", "/kb/a.md"), ("/staging/b.md", "/kb/b.md")])
    assert w.dbx.polls == 2 and failed == [("/staging/b.md", "/kb/b.md")]


def test_a_delete_batch_reads_its_status(monkeypatch):
    import time
    monkeypatch.setattr(time, "sleep", lambda s: None)
    w = _writer(monkeypatch)
    assert w.delete_many(["/kb/x.md"]) == []
