# GPT-6.3 Astra xhigh blind trial

**The model submitted a valid answer and scored 0.** It selected frame 4 and correctly identified gauge 4 as the highest and gauge 8 as the lowest. Its estimate of 19.23 mm exceeded the upper limit by 0.13499 mm.

## Why the answer failed

The wave gauges measured a difference of 18.09501 mm. The inclusive tolerance of 1.00 mm gives an accepted interval of 17.09501 to 19.09501 mm. The submitted estimate had an absolute error of **1.13499 mm**.

The [tool log](trace.jsonl) shows how the estimated magnitude changed across reconstructions. The model separated the four polarization channels, estimated the surface slope and integrated it between gauge locations.

| Step | Calculation | Estimated difference in frame 4 |
| ---: | --- | ---: |
| 8 | Two projections of the surface normal | 18.285394 and 18.366845 mm |
| 60 | Perspective correction with three slope offsets | 18.309, 18.750 and 19.190 mm |
| 63 | Perspective and second-order reference corrections, first variance setting | 19.227041 mm |
| 64 | Submitted value | 19.23 mm |

At step 8, the second projection gave a maximum in frame 4 at gauges 4 and 8, with a difference inside the tolerance. At step 63, the first setting still placed frame 4 ahead of frame 5 (19.227041 versus 19.002552 mm), but all four variance settings put the peak above the accepted interval. The submitted value matches the first setting rounded to two decimal places. Even before rounding, that estimate exceeded the upper limit by 0.132031 mm.

The error was in the final quantitative reconstruction. Different geometric and reference corrections preserved the peak location while shifting the estimated height difference across the scoring boundary. The verifier scored only the final submission.

## Execution and isolation

On 27 December 2026, a host client called the OpenAI Responses API. It supplied the original task prompt with a short instruction limiting tool use to the offline container. The model had a fresh context, no web search and two tools for running shell commands and viewing images. All 65 completed responses confirmed the requested model and reasoning effort.

Harbor ran the task in a Docker container on a single-member internal network with an isolated gateway, no default IPv4 route and no host mounts. The initial workspace contained six TIFF frames and the calibration file. The API client ran outside the container. The model received no reference solution, ground truth or verifier feedback.

The trial used a copy of the task with an offline build step. It installed the same pinned dependencies from local wheels. The prompt, images, calibration, reference solution and verifier match the submitted files. The [run summary](run.json) records the versions, resource limits, controls and exceptions.

Two earlier starts ended without submissions after an HTTP error and a TLS interruption. Both were excluded. The completed trial took 1,759.62 seconds of the 7,200-second allowance. The client recovered from five proxy errors within the same session. Two missing imports and one indexing error produced nonzero shell exits, after which the model continued and submitted normally. Harbor reported no trial exception.

## Evidence

- [answer.json](answer.json), [report.json](report.json) and [reward.txt](reward.txt) are byte-for-byte copies of the submitted answer and the two verifier outputs.
- [trace.jsonl](trace.jsonl) contains one redacted summary for each of the 64 tool calls, in order. Each line gives the step, tool, exit code and action. Selected numerical outputs accompany steps 8, 60, 63 and 64. Frame arrays run from 0 to 5 and gauge arrays from 1 to 8. The final API response reported the answer without calling a tool.

To recheck the score from the task root, write the new outputs to a fresh directory.

```sh
out=$(mktemp -d)
python3 tests/evaluate.py --gt tests/gt.json --pred authoring/astra-xhigh/answer.json \
  --reward "$out/reward.txt" --report "$out/report.json"
diff -u authoring/astra-xhigh/reward.txt "$out/reward.txt"
diff -u authoring/astra-xhigh/report.json "$out/report.json"
```
