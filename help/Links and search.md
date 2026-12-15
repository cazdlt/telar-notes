# Links and search

## Links

- `[[Note]]` links to a note by name. Use `[[folder/Note]]` when two notes share a name, `[[Note#Heading]]` for a section and `[[Note|text]]` for custom text.
- Standard `[text](url)` links work too.
- Click a link to open it. Option-click edits it instead.

## Backlinks, tags and properties

The right panel shows the current note's backlinks, outgoing links, tags and frontmatter properties. Embeds (`![[...]]`) are not counted as links.

## Graph

Open the graph from the left sidebar to see notes and the links between them.

## Search

Press `⌘K` for search (`⌘⇧P` for titles, `⌘⇧F` for content). Modes: all, title, content, tags and links — or prefix a query with `/`, `[[`, or `#` to jump straight to content, links, or tags. `⌘F` on an open note finds inside it.

## Deep links

Right-click any file in the explorer and choose **Copy link** to copy a direct URL (including the current line if that file is open).

Supported URL parameters and fragments:

- `/?open=folder/Note.md:42` or `/?open=folder/Note.md:42:8` (also `?file=...`, or `/?open=folder/Note` when unique)
- `/?open=folder/Note.md&heading=Heading` or `/?open=folder/Note.md#Heading`
- `/?open=folder/Note.md&block=id` or `/?open=folder/Note.md#^id`
- `/?vault=name&open=folder/Note&mode=read` (`read` or `edit`)
- Fragment shortcuts on the current note: `#L42`, `#L42C8`, `#Heading`, `#^id`
