"""Bounded GitHub API requests. No raw responses or credentials are persisted."""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


class APIError(RuntimeError):
    pass


class GitHubAPI:
    def __init__(self, token=None, opener=None, sleep=time.sleep):
        self.token = token if token is not None else os.environ.get("GITHUB_TOKEN", "")
        self.opener = opener or urllib.request.urlopen
        self.sleep = sleep

    def request(self, path, payload=None, authenticated=True, missing_ok=False):
        # A fixed origin prevents forwarding a token to a caller-supplied host.
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("Only GitHub API paths are accepted")
        headers = {"User-Agent": "HaunTed-profile", "Accept": "application/vnd.github+json"}
        if authenticated and self.token:
            headers["Authorization"] = "Bearer " + self.token
        data = json.dumps(payload).encode() if payload is not None else None
        if data:
            headers["Content-Type"] = "application/json"
        for attempt in range(3):
            try:
                req = urllib.request.Request("https://api.github.com" + path, data=data, headers=headers)
                with self.opener(req, timeout=30) as response:
                    result = json.loads(response.read(8_000_001))
                return result
            except urllib.error.HTTPError as error:
                if error.code == 404 and missing_ok:
                    return None
                retryable = error.code in (429, 500, 502, 503, 504) or (
                    error.code == 403 and error.headers.get("X-RateLimit-Remaining") == "0"
                )
                if not retryable or attempt == 2:
                    raise APIError(f"GitHub API HTTP {error.code}; previous assets retained") from None
                delay = 2 ** (attempt + 1)
                retry_after = error.headers.get("Retry-After")
                if retry_after:
                    try:
                        delay = max(delay, float(retry_after))
                    except ValueError:
                        delay = max(delay, (parsedate_to_datetime(retry_after) - datetime.now(timezone.utc)).total_seconds())
                reset = error.headers.get("X-RateLimit-Reset")
                if error.headers.get("X-RateLimit-Remaining") == "0" and reset:
                    delay = max(delay, float(reset) - time.time() + 1)
                if delay > 30:
                    raise APIError("GitHub rate limit; retry on the next scheduled run") from None
                self.sleep(max(0, delay))
            except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
                if attempt == 2:
                    raise APIError("GitHub API unavailable; previous assets retained") from None
                self.sleep(2 ** (attempt + 1))
        raise APIError("GitHub API unavailable")

    def graphql(self, query, variables):
        if not self.token:
            raise APIError("Set GITHUB_TOKEN in the environment; no additional secret is needed in Actions")
        data = self.request("/graphql", {"query": query, "variables": variables})
        if data.get("errors") or not data.get("data", {}).get("user"):
            # Do not log API errors: they can contain user input or private resource names.
            raise APIError("Incomplete GraphQL response; previous assets retained")
        return data["data"]["user"]["contributionsCollection"]

    def public_repositories(self, username):
        repositories = []
        for page in range(1, 101):
            # Deliberately unauthenticated: this endpoint must never discover private repos.
            batch = self.request(f"/users/{username}/repos?type=owner&per_page=100&page={page}", authenticated=False)
            if not isinstance(batch, list) or any(r.get("private") for r in batch):
                raise APIError("Public repository validation failed")
            repositories.extend(batch)
            if len(batch) < 100:
                return repositories
        raise APIError("Repository pagination limit exceeded")


def collection_query(body):
    cursor = ",$after:String" if "$after" in body else ""
    return "query($login:String!,$from:DateTime!,$to:DateTime!" + cursor + "){user(login:$login){contributionsCollection(from:$from,to:$to){" + body + "}}}"


PAGE = "pageInfo{hasNextPage endCursor} nodes"


def get_public_activity(api, username, start, end):
    """Rebuild the GitHub calendar from public contributions only.

    Private/restricted nodes are discarded in memory. Queries never request their
    names, URLs, titles, authors or contents. Anonymous account-joining activity is
    not a repository contribution and is deliberately omitted from this chart.
    """
    variables = {"login": username, "from": start.isoformat(), "to": end.isoformat(), "after": None}
    body = """
      contributionCalendar{weeks{contributionDays{date contributionCount}}}
      totalRepositoriesWithContributedCommits
      commitContributionsByRepository(maxRepositories:100){
        repository{isPrivate}
        contributions(first:100){pageInfo{hasNextPage} nodes{occurredAt commitCount}}
      }
    """
    collection = api.graphql(collection_query(body), variables)
    if collection["totalRepositoriesWithContributedCommits"] > 100:
        raise APIError("Commit repository limit exceeded; refuse partial totals")
    # Calendar dates establish coverage. Missing days never silently become zeros.
    coverage = {d["date"] for w in collection["contributionCalendar"]["weeks"] for d in w["contributionDays"]}
    days = {day: 0 for day in coverage}
    totals = {"commits": 0, "pull_requests": 0, "issues": 0, "reviews": 0, "repositories": 0}

    def add(occurred, count, kind):
        day = occurred[:10]
        if day not in days or type(count) is not int or count < 0:
            raise APIError("Invalid contribution date or count")
        days[day] += count
        totals[kind] += count

    for group in collection["commitContributionsByRepository"]:
        if group["repository"]["isPrivate"]:
            continue
        # A calendar year can contain >100 daily nodes; never truncate.
        if group["contributions"]["pageInfo"]["hasNextPage"]:
            # Re-query shorter intervals, keeping each date in exactly one segment.
            return get_public_activity_split(api, username, start, end)
        for node in group["contributions"]["nodes"]:
            add(node["occurredAt"], node["commitCount"], "commits")

    connections = [
        ("issueContributions", "issue{repository{isPrivate}}", "issue", "issues", ",excludeFirst:false,excludePopular:false"),
        ("pullRequestContributions", "pullRequest{repository{isPrivate}}", "pullRequest", "pull_requests", ",excludeFirst:false,excludePopular:false"),
        ("pullRequestReviewContributions", "repository{isPrivate}", None, "reviews", ""),
        ("repositoryContributions", "repository{isPrivate}", None, "repositories", ",excludeFirst:false"),
    ]
    for field, fragment, nested, kind, options in connections:
        cursor = None
        for _ in range(100):
            body = f"{field}(first:100,after:$after{options}){{{PAGE}{{occurredAt isRestricted {fragment}}}}}"
            result = api.graphql(collection_query(body), {**variables, "after": cursor})[field]
            for node in result["nodes"]:
                if node["isRestricted"]:
                    continue
                repository = node[nested]["repository"] if nested else node["repository"]
                if not repository["isPrivate"]:
                    add(node["occurredAt"], 1, kind)
            if not result["pageInfo"]["hasNextPage"]:
                break
            cursor = result["pageInfo"]["endCursor"]
            if not cursor:
                raise APIError("Invalid pagination cursor")
        else:
            raise APIError("Contribution pagination limit exceeded")
    return days, totals


def get_public_activity_split(api, username, start, end):
    from datetime import timedelta

    if (end - start).days < 2:
        raise APIError("Unable to retrieve a complete contribution interval")
    middle_day = start.date() + timedelta(days=(end.date() - start.date()).days // 2)
    middle = datetime.combine(middle_day, datetime.min.time(), timezone.utc)
    left, lt = get_public_activity(api, username, start, middle - timedelta(microseconds=1))
    right, rt = get_public_activity(api, username, middle, end)
    if set(left) & set(right):
        raise APIError("Overlapping calendar intervals")
    return left | right, {key: lt[key] + rt[key] for key in lt}
