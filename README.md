A/B on `windows-latest`: Bazel master vs. master with a fix that keeps persistent workers whose
memory can't be measured alive. The harness builds a generated Java workspace (80 libraries)
cold, then twice after an API change, and records wall time and worker processes started per build.
