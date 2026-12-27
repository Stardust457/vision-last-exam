# GPT-6.3 Astra xhigh blind trial

**The model passed on 27 December 2026.** All 225 colors were correct, including all 23 marks that encountered two lights. This trial provides no evidence of a flagship failure. One run cannot establish a success rate.

## What the tool outputs show

These comparisons were computed after submission. The agent received no comparison results or verifier feedback.

| Response | Observed operation | Incorrect cells |
| --- | --- | ---: |
| 10 and 11 | Interpolated motion from the silhouette corners | 12 |
| 16 | Used filtered marker responses and a smooth deforming grid | 1 |
| 24 | Jointly fitted marker positions, boundaries and motion | 1 |
| 48 | Used dense local registration | 0 |
| 50 | Wrote and read back the final JSON file | 0 |

At response 16 the only error was row 2, column 8. The estimate missed yellow and left this cell white. The DOT track reached 130.46 pixels from the yellow center at frame 015. The joint fit recovered that contact but introduced an apparent blue contact at frame 149 for row 2, column 15. That mark last met blue at frame 020 and red at frame 134 in the DOT measurements. It then approached blue to within 138.39 pixels, outside the 135-pixel disk. The dense fit changed only this cell, leaving it red. The first completely correct printed grid was at response 48.

[Stage comparisons](stages.json) list each error as one-based row, column, expected code and predicted code. The [color confusion matrix and subsets](diagnostics.json) use the final submitted answer. These intermediate grids were produced in one trial. They are not separate attempts.

## Isolation and reproduction

The host made 52 completed OpenAI Responses API requests with model `gpt-6.3-astra` and reasoning effort `xhigh`. The initial context contained tool instructions and the task prompt only. Agent tools were shell execution and image viewing inside the isolated container. Search and response storage were disabled. The host retained the credentials. Eight connection failures were retried in the same session at steps 20, 43 and 51.

Harbor 0.31.0 used Docker Engine 29.10.2, 4 CPUs and 8 GiB. The guest had no external default route. The Docker network had one member, an isolated gateway and no default route. There were no host mounts or elevated privileges. An offline build override used the pinned packages from local wheels. The initial workspace had 150 JPEGs and one calibration file. All 160 runtime files matched the frozen task byte for byte after retrieval. Authoring materials were outside the runtime package.

The Harbor agent phase took 1,440.633 seconds under a 7,200-second limit. The host client measured 1,599.805 seconds including retries. The clocks were recorded separately. Harbor reported no exception. A post-run file transfer failed when the local SSH identity path changed. The completed result was retrieved from the same guest after restoring the path. No model requests were repeated for retrieval. The oracle scored 1, the empty control scored 0, and all ten Linux verifier test groups passed.

[Run record](run.json) · [51 tool summaries](trace.jsonl) · [Unmodified answer](answer.json) · [Verifier report](report.json) · [Reward](reward.txt)
