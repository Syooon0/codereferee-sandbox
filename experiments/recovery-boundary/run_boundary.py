"""Run Pod deletion on two pinned HTTP applications near the recovery bound."""

import json
import sys

import run as benchmark

FIXTURES = {
    "go": {
        "target": ("render-examples/go-web-server", "master", "589deed45c95725fbaabcf7011ee361d78702c8d"),
        "health": "/",
        "build": """FROM golang:1.25-alpine AS build
WORKDIR /src
COPY go.mod main.go page.html ./
RUN CGO_ENABLED=0 go build -o /server .
FROM alpine:3.22
COPY --from=build /server /server""",
        "start": "/server",
    },
    "ruby": {
        "target": ("crguezl/sinatra-simple", "master", "62c1dc1f88efe83303ab7a785f195776704071e1"),
        "health": "/hi",
        "build": """FROM ruby:3.3-slim
WORKDIR /app
RUN gem install sinatra -v 3.2.0 --no-document && gem install webrick -v 1.9.1 --no-document
COPY hi.rb .""",
        "start": "ruby hi.rb -o 0.0.0.0 -p 8080",
    },
}


def make_patch(repo, stack, delay):
    fixture = FIXTURES[stack]
    start = ["/bin/sh", "-c", f"sleep {delay}; exec {fixture['start']}"]
    (repo / "Dockerfile").write_text(
        f"{fixture['build']}\nEXPOSE 8080\nENTRYPOINT {json.dumps(start)}\n"
    )
    config = repo / ".codereferee" / "validation.yaml"
    config.parent.mkdir(exist_ok=True)
    config.write_text(
        "version: 1\nservice:\n  dockerfile: Dockerfile\n  buildContext: .\n"
        f"  port: 8080\n  healthPath: {fixture['health']}\n  replicas: 1\n"
    )
    benchmark.git(repo, "add", "--intent-to-add", "--", "Dockerfile", ".codereferee/validation.yaml")
    return benchmark.git(repo, "diff", "--", "Dockerfile", ".codereferee/validation.yaml")


if __name__ == "__main__":
    stack, delay = sys.argv[1:]
    benchmark.run_trials(stack, int(delay), FIXTURES[stack]["target"], make_patch, "boundary")
