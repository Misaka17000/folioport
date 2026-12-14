# Source and attribution

FolioPort is independently maintained and distributed under the [GNU Affero General
Public License, version 3](LICENSE). New deployment and test code is copyright
© 2026 FolioPort contributors. Keep this file with redistributed copies.

The design was informed by the [flin16/zot-data](https://github.com/flin16/zot-data)
deployment and experience operating a derivative. This repository starts with a
new history. It does not import that project's source tree, local databases, login
pages, patches or container images.

## Build inputs

[The lock file](upstream.lock.json) identifies the exact source revisions.
[The preparation script](tools/prepare.py) exports Git objects, excluding local
working files. [The build adapter](api/adapt.php) checks upstream file hashes before
modifying the attachment controller, storage, full text and note models. It marks
the modified files and leaves their original copyright and licensing notices in place. No upstream license is replaced by the license of this repository.

| Component | Origin and scope |
| --- | --- |
| Data Server | [Source](https://github.com/zotero/dataserver) and [COPYING](https://github.com/zotero/dataserver/blob/master/COPYING). Copyright © Corporation for Digital Scholarship and respective authors. AGPLv3. |
| Item schema | [Schema](https://github.com/zotero/zotero-schema). Retrieved for the local build. No separate redistribution license is asserted here. |
| Zend Framework 1 | [Release 1.12.20](https://github.com/zendframework/zf1/tree/release-1.12.20). The library and its LICENSE.txt stay together in the local build. |
| PHP dependencies | The upstream lock and [the note sanitizer lock](api/notes/composer.lock) select dependencies. Each package retains its original license. |

This repository distributes build instructions. No prebuilt application images
are published. Before redistributing binaries, review every dependency's terms,
including the schema. For a network deployment of a modified AGPL program, make
the corresponding source for the actual deployed revision, modifications and
build scripts available to its users. Exclude credentials and private records.

Zotero is a registered trademark of the Corporation for Digital Scholarship.
The name appears here to identify compatibility and source projects. FolioPort
is unaffiliated with that organization. See the [trademark policy](https://www.zotero.org/support/terms/trademark).
