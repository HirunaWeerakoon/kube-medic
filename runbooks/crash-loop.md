# Crash loop

Keywords: CrashLoopBackOff, crash, restarting, exit

The container starts, exits with an error, and Kubernetes keeps restarting it.

## Check
- Read the logs from the previous run.
- Look for a missing environment variable, config file or dependency.
- Check the command and arguments in the pod spec.

## Fix
Correct the error shown in the logs, then redeploy.