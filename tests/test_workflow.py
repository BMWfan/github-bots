"""Only the owner can start an agent, and only its own branches are written."""

import contextlib
import http.client
import io
import json
import os
import re
import socket
from pathlib import Path

import pytest
import yaml

JOB = yaml.load(
    (Path(__file__).parents[1] / ".github/workflows/issue-commands.yml").read_text(), Loader=yaml.BaseLoader
)["jobs"]["command"]
SCRIPT = JOB["steps"][0]["run"].split("<<'PY'\n")[1].split("\nPY")[0]
OWNER, BOT = 5577540, 41898282


def evaluate(expression, github, agents="codex claude"):
    """Evaluate the small subset of GitHub expressions these workflows use."""

    def lookup(match):
        value = github
        for key in match[0].split(".")[1:]:
            value = value.get(key) if isinstance(value, dict) else None
        return repr(value)

    parts = re.split(r"('[^']*')", " ".join(expression.split()))
    for index in range(0, len(parts), 2):
        text = re.sub(r"\bgithub(?:\.\w+)+", lookup, parts[index])
        text = text.replace("inputs.agents", repr(agents))
        text = text.replace("&&", " and ").replace("||", " or ")
        parts[index] = re.sub(r"!(?!=)", " not ", text)
    functions = {
        "startsWith": lambda text, prefix: (text or "").lower().startswith(prefix.lower()),
        "contains": lambda text, part: part.lower() in (text or "").lower(),
    }
    return eval("".join(parts).strip(), {"__builtins__": {}}, functions)


def event(text, kind="issue_comment", author=OWNER, pull=False, commenter=OWNER, **changes):
    issue = {"title": "Title", "body": text if kind == "issues" else "Body", "user": {"id": author}}
    if pull:
        issue["pull_request"] = {"url": "x"}
    github = {
        "repository_owner_id": str(OWNER), "actor_id": str(OWNER), "triggering_actor": "BMWfan",
        "run_attempt": "1", "event_name": kind, "event": {"issue": issue},
    }
    if kind == "issue_comment":
        github["event"]["comment"] = {"body": text, "user": {"id": commenter}}
    return github | changes


@pytest.mark.parametrize("text", ["/codex x", "@codex x", "/claude x", "@claude x", "/codex"])
@pytest.mark.parametrize("kind", ["issue_comment", "issues"])
def test_owner_commands_start(text, kind):
    assert evaluate(JOB["if"], event(text, kind))


@pytest.mark.parametrize("author", [OWNER, BOT])
def test_pull_request_comments_start(author):
    assert evaluate(JOB["if"], event("/codex x", author=author, pull=True))


@pytest.mark.parametrize(
    "github",
    [
        event("please run /codex"),
        event("/codex x", commenter=1),
        event("/codex x", author=1),
        event("/codex x", author=1, pull=True),
        event("/codex x", author=BOT),
        event("/codex x", actor_id="1"),
        event("/codex x", triggering_actor="someone"),
        event("/codex x", repository_owner_id="1"),
        event("/codex x", run_attempt="2"),
    ],
)
def test_everything_else_is_ignored(github):
    assert not evaluate(JOB["if"], github)


def test_comments_from_apps_are_ignored():
    github = event("/codex x")
    github["event"]["comment"]["performed_via_github_app"] = {"slug": "x"}
    assert not evaluate(JOB["if"], github)


def test_repository_can_offer_one_agent():
    assert evaluate(JOB["if"], event("/codex x"), "codex")
    assert not evaluate(JOB["if"], event("/claude x"), "codex")


def line(**value):
    return json.dumps(value).encode() + b"\n"


def change(**value):
    return line(**({
        "phase": "publish", "pull": 0, "branch": "codex/issue-5", "base": "main", "sha": "s", "tree": "t",
        "changes": [{"path": "a.py", "sha": None}], "title": "fix: a", "body": "B",
    } | value))


START, FINISH = line(phase="start", body="s"), line(phase="finish", body="f" * 13000)


def talk(lines, fail=(), offline=False, number=5):
    """Run the script against a synthetic service and GitHub API."""
    calls, sent = [], []

    class Connection:
        def __init__(self, host, timeout):
            assert host == "api.github.com"

        def request(self, method, url, body, headers):
            self.url = url
            calls.append((method, url.removeprefix("/repos/o/r"), json.loads(body)))

        def getresponse(self):
            status = 403 if any(self.url.endswith(item) for item in fail) else 201
            data = json.dumps({"id": 5, "number": 12, "sha": "n" * 40, "user": {"login": "github-actions[bot]"}})
            return type("Response", (), {"status": status, "read": lambda self, *args: data.encode()})()

        def close(self):
            pass

    class Service:
        def __init__(self, family):
            self.lines = list(lines)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def settimeout(self, value):
            pass

        def connect(self, address):
            if offline:
                raise ConnectionRefusedError

        def sendall(self, data):
            sent.append(data)

        def makefile(self, mode):
            return type("Stream", (), {"readline": self.readline})()

        def readline(self, size):
            item = self.lines.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

    code = 0
    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(io.StringIO()):
        patch.setattr(http.client, "HTTPSConnection", Connection)
        patch.setattr(socket, "socket", Service)
        patch.setattr(os, "environ", dict(
            GITHUB_REPOSITORY_ID="1", GITHUB_RUN_ID="2", ISSUE_NUMBER=str(number), REQUEST_ID="9",
            GITHUB_REPOSITORY="o/r", GITHUB_EVENT_NAME="issue_comment", STATUS_TOKEN="synthetic"))
        try:
            exec(compile(SCRIPT, "issue-commands", "exec"), {})
        except Exception:
            code = 1
    return calls, sent, code


def test_answer_and_reaction():
    calls, _, code = talk([START, FINISH, b"review-ready\n"])
    assert [call[:2] for call in calls] == [
        ("POST", "/issues/5/comments"), ("POST", "/issues/comments/9/reactions"), ("PATCH", "/issues/comments/5")]
    assert code == 0


def test_change_becomes_a_draft():
    calls, sent, code = talk([START, change(), FINISH, b"review-ready\n"])
    assert calls[5][:2] == ("POST", "/pulls") and calls[5][2]["draft"] is True
    assert sent[2] == b"published 12\n" and code == 0


def test_waiting_command_uses_one_comment_and_one_reaction():
    waiting = line(phase="start", body="waiting")
    calls, _, code = talk([waiting, START, change(), FINISH, b"review-ready\n"])
    assert [call[:2] for call in calls if "/comments" in call[1]] == [
        ("POST", "/issues/5/comments"), ("POST", "/issues/comments/9/reactions"),
        ("PATCH", "/issues/comments/5"), ("PATCH", "/issues/comments/5")]
    assert code == 0


def test_existing_pull_request_is_not_forced():
    calls, sent, _ = talk([START, change(pull=3), FINISH, b"review-ready\n"])
    assert calls[4][:2] == ("PATCH", "/git/refs/heads/codex/issue-5") and calls[4][2]["force"] is False
    assert sent[2] == b"published 3\n"


def test_branch_remains_when_github_refuses_the_pull_request():
    assert talk([START, change(), FINISH, b"review-ready\n"], ["/pulls"])[1][2] == b"branch\n"


@pytest.mark.parametrize("branch", ["main", "feature/x", "codex/issue-x", "codex/issue-5/../../main"])
def test_other_branches_are_never_written(branch):
    calls, sent, code = talk([START, change(branch=branch), FINISH, b"blocked\n"])
    assert sent[2] == b"failed\n" and code == 1
    assert not any("/git/" in call[1] for call in calls)


def failures(calls):
    return [call[:2] for call in calls if "/actions/runs/2" in call[2].get("body", "")]


def test_offline_service_is_reported():
    calls, _, code = talk([], offline=True)
    assert failures(calls) == [("POST", "/issues/5/comments")] and code == 1


@pytest.mark.parametrize("end", [b"", b"blocked\n", TimeoutError(), b"not json\n"])
def test_failure_replaces_the_progress_comment(end):
    calls, _, code = talk([START, end])
    assert failures(calls) == [("PATCH", "/issues/comments/5")] and calls[-1][0] == "PATCH"
    assert code == 1


@pytest.mark.parametrize("end", [b"", b"blocked\n", TimeoutError()])
def test_failure_keeps_a_posted_answer(end):
    calls, _, code = talk([START, FINISH, end])
    assert not failures(calls) and code == 1


def test_failure_falls_back_to_a_new_comment():
    calls, _, code = talk([START, b""], ["/issues/comments/5"])
    assert failures(calls) == [("PATCH", "/issues/comments/5"), ("POST", "/issues/5/comments")] and code == 1


def test_unreportable_failure_still_fails():
    assert talk([], ["/issues/5/comments"], offline=True)[2] == 1


def test_preflight_failure_posts_nothing():
    calls, _, code = talk([], offline=True, number=0)
    assert not calls and code == 1


@pytest.mark.parametrize("end", [b"ignored\n", b"review-ready\n"])
def test_success_reports_no_failure(end):
    calls, _, code = talk([end])
    assert not calls and code == 0


def connector_event(text, **changes):
    github = event(text, **changes)
    github["event"]["action"] = "created"
    github["event"]["comment"]["performed_via_github_app"] = {
        "id": 1144995, "slug": "chatgpt-codex-connector",
    }
    return github


@pytest.mark.parametrize("agent", ["codex", "claude"])
@pytest.mark.parametrize("repository", ["owner/one", "owner/two"])
def test_connector_slash_commands(agent, repository):
    for suffix in ("", " inspect"):
        github = connector_event("/" + agent + suffix, repository=repository)
        assert evaluate(JOB["if"], github, agent)
        assert not evaluate(JOB["if"], github, "claude" if agent == "codex" else "codex")
    assert evaluate(JOB["if"], connector_event("/" + agent + " inspect", author=BOT, pull=True))


@pytest.mark.parametrize("text", ["@codex x", "@claude x", "/codexbot", "/claude-x", " /codex x", "run /claude"])
def test_connector_rejects_other_forms(text):
    assert not evaluate(JOB["if"], connector_event(text))


@pytest.mark.parametrize("changes", [
    {"commenter": 1}, {"author": 1}, {"actor_id": "1"}, {"triggering_actor": "other"},
    {"run_attempt": "2"}, {"repository_owner_id": "1"}, {"author": BOT},
])
def test_connector_keeps_owner_checks(changes):
    assert not evaluate(JOB["if"], connector_event("/codex test", **changes))


def test_connector_only_new_comments_and_exact_app():
    github = connector_event("/claude test")
    data = github["event"]
    data["action"] = "edited"
    assert not evaluate(JOB["if"], github)
    data["action"] = "created"
    app = data["comment"]["performed_via_github_app"]
    data["issue"]["performed_via_github_app"] = app.copy()
    data["issue"]["title"] = "/claude test"
    assert not evaluate(JOB["if"], github | {"event_name": "issues"})
    app["id"] = 1
    assert not evaluate(JOB["if"], github)
    app.update(id=1144995, slug="other")
    assert not evaluate(JOB["if"], github)
