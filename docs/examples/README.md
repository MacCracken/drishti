# Examples

Code to start from, all of it run by a gate, so none of it is kept here a second time:

| what | where | run by |
|---|---|---|
| a program that links the bundle as a consumer does, codes a picture or two of AV1, H.264, VP8 and VP9 and decodes them again, and decodes two pictures each of others' H.265, VP8 and VP9 | [`programs/smoke.cyr`](../../programs/smoke.cyr) | `make build` |
| the loops of [`docs/api.md`](../api.md), which decode and encode each family, and the walkthroughs of [the guide](../guides/getting-started.md): a file's codec and size, H.264 input in pieces | [`tests/docs.tcyr`](../../tests/docs.tcyr) | `cyrius test tests/docs.tcyr` |

Nine programs do a whole job on files, at fixed paths under the directory they are run in (`build/`); the comment at the
head of each says what it reads, writes and prints. They are the gates' drivers, not tools, and spend time on
checks of their own; `programs/bench-*.cyr` time the same work without them.

| from | to | program |
|---|---|---|
| an AV1 `.ivf` | a raw file a picture | [`programs/conformance.cyr`](../../programs/conformance.cyr) |
| raw pictures | an AV1 `.ivf` | [`programs/enc-check.cyr`](../../programs/enc-check.cyr) |
| an H.264 byte stream | raw pictures | [`programs/h264-conformance.cyr`](../../programs/h264-conformance.cyr) |
| raw 4:2:0 pictures | an H.264 byte stream | [`programs/h264-enc.cyr`](../../programs/h264-enc.cyr) |
| an H.265 byte stream | raw pictures | [`programs/h265-decode.cyr`](../../programs/h265-decode.cyr) |
| a VP8 `.ivf` | raw pictures | [`programs/vp8-conformance.cyr`](../../programs/vp8-conformance.cyr) |
| raw 4:2:0 pictures | a VP8 `.ivf` | [`programs/vp8-enc.cyr`](../../programs/vp8-enc.cyr) |
| a VP9 `.ivf` | raw pictures | [`programs/vp9-conformance.cyr`](../../programs/vp9-conformance.cyr) |
| raw 4:2:0 pictures | a VP9 `.ivf` | [`programs/vp9-enc.cyr`](../../programs/vp9-enc.cyr) |

For the third, from the repository's root:

```sh
cyrius build programs/h264-conformance.cyr build/drishti-h264-conformance
cp STREAM.264 build/h264-input.264
build/drishti-h264-conformance      # the pictures, planes Y U V, 8 bits: build/h264-out.yuv
```

The fifth goes the same way, from `build/h265-input.265` to `build/h265-out.yuv`, whose samples are a byte each where luma and
chroma have 8 bits, else two, the lowest first. Its switches are files beside them, which stay until they are deleted:
`build/h265-check` holds each picture to the stream's hash of it and stops at one that is not so, `build/h265-highest` has the
highest temporal sub-layer to decode, a digit, and `build/h265-again` decodes the stream a second time, for the gate.
