# Symlink moves and safe temporary files

Issue: #287. Governing record: [ADR 0006](../../adr/0006-symlink-entity-policy.md),
decisions 1 and 4: links are relative, and no link points outside the run directory.

## Problem

A symlinked asset holds link text that is relative to its own folder. A move renames
the link and keeps the text, so at another folder depth the link points somewhere else.
Hierarchy moves have a second fault: they resolve the source path, so they move the
file behind the link and leave the link. Later writes reuse predictable temporary names
without checking them, so they can go through a link or replace another asset.

## Scope

### Moving a link

- A target is the path the link names, one level, read before the event. A link to a
  link stays a link to that link.
- `move_asset`, `rename_file`, `archive_file` and `move_between_roots`: when the link
  text is still correct at the destination, the link is renamed as before. Otherwise
  the old link is removed and a link with the new relative text is created at the
  destination. A file already at the destination is replaced, as in an ordinary move.
- Hierarchy moves act on the directory entry, not on what it resolves to. When the same
  event also moves the target, the link gets the target's new path. This includes swaps.
- Links, targets and the run directory are compared in one resolved spelling, so an
  output path that itself goes through a symlink works.
- A move fails when the link's target is outside the run directory, or when the
  destination is the link's own target, for single and hierarchy moves alike. The run
  then ends with the usual filesystem failure and its library is removed.
- A move also fails when a folder is at the asset's path. A renamed folder would carry
  links whose text does not fit the new location.
- A hardlink to a symlinked asset links the file behind the symlink, not the symlink.

Slow copies, remuxes and other events that write content are not link moves. As today,
they leave a regular file at the linked asset's path and do not change the old target.
`add_file` after `delete_file` also restores a regular file.

### Moving the file a link points at

The planner changes only the moved asset's location, and the journal names only that
asset. The materializer does the same: links that the event does not move are left
alone, as an ordinary `mv` would leave them, and can then dangle inside the run
directory. This is today's behavior. The manifest keeps the link's row and hash.

### Folders of the files that events use

Exclusive creation protects a file name, not the folders above it. Each event that
writes, moves or removes a library file therefore resolves the folder of every path it
uses, and fails when that folder is outside `library/`. This covers the filesystem,
slow-copy, media, sidecar and corruption handlers in both `materialize` and `run`.

### Temporary and restored files

- Each media, sidecar and corruption temporary file is created exclusively before it is
  written. The first name tried is today's `<stem>.tmp.<seed><suffix>`. If anything has
  that name, including a dangling link, the next numbered name is used.
- `add_file` writes a temporary file and renames it into place, so a link at the
  destination is replaced and its target is not written.
- `slow_copy_start` creates its `temp_path` exclusively in both `materialize` and `run`.
  The scenario chooses that name and the journal records it, so an occupied name is a
  failure and not a rename.
- ffmpeg writes exactly the temporary file. Image outputs get an option that turns off
  derived names, subtitle extraction names its format, and an output extension that is not
  a known single-file container or image format is a failure.
- A slow copy writes to and renames only the file that its start created, in both
  `materialize` and `run`. If another event has put something else at `temp_path`, the
  next write or the commit fails. The check compares type, size and modification time as
  well as the inode number, because a filesystem can reuse the number.
- Hierarchy temporary names and destinations count a dangling link as occupied.

### Failure model

- **Actors and deployments:** one process per run, on Linux or macOS, with a trusted
  scenario. CI and developer machines.
- **Covered:** timeline events that move links, targets or both; names that are already
  taken by an asset or link of the same run.
- **Accepted:** `touch_mtime` and the permission events change metadata of the file a
  link points at, inside `library/` only, as `touch` and `chmod` do. They write no
  content. A crash between removing and creating a link leaves a run without a success
  sentinel; recovery is a new run.
- **Limit:** paths are compared by spelling. On a filesystem that ignores case, a move
  to a case variant of the link's own target is not detected. The effect stays in `library/`.
- **Assumed:** no other process changes the run directory during a command.
- **Out of scope:** links planted between commands (#274); dangling links as a scenario
  feature (#195).

## Success

1. For the thirteen move actions listed in the filesystem dispatcher, a moved link names
   the same target as before, or that target's new path when the event moves both.
2. The places that create links (synthesized symlinks and hardlinks, and moves) leave
   their targets inside the run directory; a move that cannot do so fails.
3. The content writers named above do not write through a link or replace another
   asset through a temporary name, and use no folder outside `library/`.
4. Tests cover shallower and deeper moves, episode swaps and season changes for
   series, `renumber_disc` for albums, moves of link and target together, and a link at
   a temporary name.

## Compatibility

There is no schema, CLI or journal change. Existing run directories are not rewritten.
Replaying a bundle with moved links gives corrected links. A scenario now fails when:

- a slow copy and another asset use the same `temp_path`;
- an event uses a path whose folder is outside `library/`, or moves a folder; or
- ffmpeg must write a file whose extension is not a known single-file format.

Recorded commands for image posters, embedded cover art and subtitle extraction have extra
output options; the bytes are the same.
`docs/user/python-api.md` keeps its trusted-input warning and says what #274 leaves open.
