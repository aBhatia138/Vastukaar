from src.verification.models import WorkspaceSnapshot, WorkspaceDiff

class IncompleteSnapshotError(RuntimeError):
    #Raised when a workpsace snapshot is incomplete 
    pass 

def compare_snapshots(
    baseline: WorkspaceSnapshot,
    final: WorkspaceSnapshot
) -> WorkspaceDiff:

    if not isinstance(baseline, WorkspaceSnapshot):
        raise TypeError(
            "baseline must be of type WorkspaceSnapshot. "
        )

    if not isinstance(final, WorkspaceSnapshot):
        raise TypeError(
            "final must be of type WorkspaceSnapshot. "
        )
    
    if not baseline.complete:
        raise IncompleteSnapshotError(
            "Cannot compare snapshots; the baseline snapshot is incomplete. "
        )

    if not final.complete:
        raise IncompleteSnapshotError(
            "Cannot compare snapshots; the final snapshot is incomplete. "
        )

    baseline_paths = set(baseline.entries)
    final_paths = set(final.entries)

    created = final_paths - baseline_paths
    deleted = baseline_paths - final_paths

    common_paths = baseline_paths & final_paths 

    modified = {
        path for path in common_paths
        if baseline.entries[path] != final.entries[path]
    }

    return WorkspaceDiff(
        created=tuple(sorted(created)),
        modified=tuple(sorted(modified)),
        deleted=tuple(sorted(deleted))
    )

