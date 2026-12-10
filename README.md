# AI-Capstone2
Second batch of Capstone project

# Install spec-kit
uv tool install specify-cli --from git+https://github.com/github/spec-kit.git@vX.Y.Z

# Initialize the project
specify init <PROJECT_NAME> --integration claude

# Run this comman periodically to learn whether a newer spec-kit release is available
specify self check

# Identy bug and fix a bug
specify extension add bug

In agent chat, use the same slug for each step:

/speckit-bug-assess "symptom" slug=login
/speckit-bug-fix slug=login
/speckit-bug-test slug=login


