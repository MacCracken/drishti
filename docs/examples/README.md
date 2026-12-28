# Examples

Code to start from, all of it run by a gate, so none of it is kept here a second time:

| what | where | run by |
|---|---|---|
| a program that links the bundle as a consumer does, codes a picture or two of AV1 and H.264 and decodes them again | [`programs/smoke.cyr`](../../programs/smoke.cyr) | `make build` |
| the loops of [`docs/api.md`](../api.md), which decode and encode each family, and the walkthroughs of [the guide](../guides/getting-started.md): a file's codec and size, H.264 input in pieces | [`tests/docs.tcyr`](../../tests/docs.tcyr) | `cyrius test tests/docs.tcyr` |

Four programs do a whole job on files, at fixed paths under the directory they are run in (`build/`); the comment at the
head of each says what it reads, writes and prints. They are the gates' drivers, not tools, and spend time on
checks of their own; `programs/bench-*.cyr` time the same work without them.

| from | to | program |
|---|---|---|
| an AV1 `.ivf` | a raw file a picture | [`programs/conformance.cyr`](../../programs/conformance.cyr) |
| raw pictures | an AV1 `.ivf` | [`programs/enc-check.cyr`](../../programs/enc-check.cyr) |
| an H.264 byte stream | raw pictures | [`programs/h264-conformance.cyr`](../../programs/h264-conformance.cyr) |
| raw 4:2:0 pictures | an H.264 byte stream | [`programs/h264-enc.cyr`](../../programs/h264-enc.cyr) |

For the third, from the repository's root:

```sh
cyrius build programs/h264-conformance.cyr build/drishti-h264-conformance
cp STREAM.264 build/h264-input.264
build/drishti-h264-conformance      # the pictures, planes Y U V, 8 bits: build/h264-out.yuv
```
