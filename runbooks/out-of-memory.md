# Out of memory

Keywords: OOMKilled, memory, 137

The container used more memory than its limit and was killed (exit code 137).

## Check
- Compare the memory limit with what the application really needs.
- Does memory grow steadily over time? That suggests a leak.

## Fix
Raise `resources.limits.memory`, or reduce what the application holds in memory.