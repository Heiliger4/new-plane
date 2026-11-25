"""
The performance side of seed_demo_workspaces: profile pictures, the Employee of the Month spotlight, lead and director
ratings, and the KPI calculations that turn them (with the completed work) into scores, leaderboards and the
Employee of the Month. Everything goes through the app's API as the person who would do it; the scores themselves
always come from the app's KPI engine, started the same way as the "Recalculate" button.
"""

# Python imports
import time
from datetime import datetime, timedelta

# Third party imports
import requests
from django.core.management.base import CommandError
from django.db.models import Max
from django.utils import timezone

# Module imports
from plane.db.models import AwardImage, Issue, KPICalculationRun, KPIMemberRating, ProjectTeam, User
from plane.db.models.kpi_framework import KPICalculationStatus
from plane.utils.kpi_framework.engine import month_bounds

from seed.data import demo_workspaces as data
from seed.lib.profile_pictures import PORTRAITS, download_portrait
from seed.lib.images import face_avatar_png, medal_png

# More free stock portraits once the curated photos run out, so nobody shares a face
EXTRA_PORTRAIT_URL = "https://randomuser.me/api/portraits/{group}/{number}.jpg"
EXTRA_PORTRAIT_GROUPS = {"female": "women", "male": "men"}
# The departments every workspace starts with; the seed removes the ones its workspaces leave empty
BUILT_IN_DEPARTMENTS = {"frontend", "backend", "infra", "dba", "scrum"}
CALCULATION_TIMEOUT = 600
# slow connections: a photo gets a few tries before a face is drawn instead
DOWNLOAD_ATTEMPTS = 3
DOWNLOAD_TIMEOUT = 20


def download_extra_portrait(group, number, timeout=DOWNLOAD_TIMEOUT):
    url = EXTRA_PORTRAIT_URL.format(group=EXTRA_PORTRAIT_GROUPS[group], number=number)
    try:
        response = requests.get(url, timeout=timeout)
    except requests.RequestException:  # offline or blocked: a face is drawn instead
        return None
    if response.status_code == 200 and response.headers.get("Content-Type", "").startswith("image/jpeg"):
        return response.content
    return None


class DemoPerformanceMixin:
    # ------------------------------------------------------------------------------------------------- media
    def upload(self, upload_data, content, content_type, filename):
        """Send a file to object storage with the presigned form the API handed out, as the browser does."""
        try:
            response = requests.post(
                upload_data["url"],
                data=upload_data["fields"],
                files={"file": (filename, content, content_type)},
                timeout=60,
            )
        except requests.RequestException as error:
            raise CommandError(f"Could not reach object storage at {upload_data['url']}: {error}") from None
        if response.status_code not in (200, 201, 204):
            raise CommandError(f"Object storage refused {filename}: {response.status_code} {response.text[:300]}")

    def portrait(self, first_name, index):
        """A portrait for the index-th person of their group: curated photos first, then more stock photos."""
        group = "female" if first_name.lower() in data.WOMEN else "male"
        curated = PORTRAITS[group]
        content = None
        for _ in range(DOWNLOAD_ATTEMPTS):
            content = (
                download_portrait(curated[index], timeout=DOWNLOAD_TIMEOUT)
                if index < len(curated)
                else download_extra_portrait(group, 10 + index - len(curated))
            )
            if content:
                break
        if content:
            return content, "image/jpeg", "portrait.jpg"
        return face_avatar_png(f"{first_name}-{index}"), "image/png", "face.png"

    def seed_pictures(self, people):
        """
        Each person uploads a profile picture through the profile settings flow. A picture someone chose is kept;
        only a missing one, or a face a seed drew because the photo couldn't be downloaded, is (re)placed.
        """
        counters = {"female": 0, "male": 0}
        for first_name, last_name, *_ in people:
            group = "female" if first_name.lower() in data.WOMEN else "male"
            index = counters[group]
            counters[group] += 1
            user = User.objects.get(email=data.email(first_name, last_name))
            drawn = bool(user.avatar_asset_id) and (user.avatar_asset.attributes or {}).get("name") == "face.png"
            if (user.avatar_asset_id or user.avatar) and not drawn:
                self.track("ProfilePicture", False)
                continue
            content, content_type, name = self.portrait(first_name, index)
            if drawn and name == "face.png":
                # still no photo: keep the face already there
                self.track("ProfilePicture", False)
                continue
            self.track("ProfilePicture", True)
            attributes = {"name": name, "type": content_type, "size": len(content)}
            slot = self.api(user, "post", "assets/v2/user-assets/", {**attributes, "entity_type": "USER_AVATAR"})
            self.upload(slot["upload_data"], content, content_type, name)
            self.api(user, "patch", f"assets/v2/user-assets/{slot['asset_id']}/", {"attributes": attributes})

    def seed_award_images(self, workspace):
        """The medal pictures floating in the Employee of the Month spotlight, added in Settings, Performance."""
        existing = set(AwardImage.objects.filter(workspace=workspace).values_list("title", flat=True))
        base = f"workspaces/{workspace.slug}/performance/award-images"
        for order, (title, colour) in enumerate(data.AWARDS):
            self.track("AwardImage", title not in existing)
            if title in existing:
                continue
            content = medal_png(colour)
            name = f"{title.lower().replace(' ', '-')}.png"
            created = self.api(
                self.owner,
                "post",
                f"{base}/",
                {"title": title, "display_order": order, "name": name, "type": "image/png", "size": len(content)},
            )
            self.upload(created["upload_data"], content, "image/png", name)
            self.api(self.owner, "patch", f"{base}/{created['award_image']['id']}/", {"is_uploaded": True})

    # ------------------------------------------------------------------------------------------------- departments
    def tidy_departments(self, workspace, home):
        """
        Put the owner in `home` and remove the built-in departments the workspace leaves empty, with the normal
        admin actions, so the Employee of the Month carousel shows the workspace's real departments. The app adds
        the built-in ones back when someone new joins without a department.
        """
        base = f"workspaces/{workspace.slug}/global-teams"
        teams = {team["name"]: team for team in self.api(self.owner, "get", f"{base}/")["teams"]}
        owner_id = str(self.owner.id)
        current = next((team for team in teams.values() if owner_id in team["member_ids"]), None)
        target = teams[home]
        if current is None or current["id"] != target["id"]:
            if current is not None:
                remaining = [member for member in current["member_ids"] if member != owner_id]
                current = self.api(self.owner, "patch", f"{base}/{current['id']}/", {"member_ids": remaining})
            self.api(self.owner, "patch", f"{base}/{target['id']}/", {"member_ids": [*target["member_ids"], owner_id]})
        if not target["is_default"]:
            self.api(self.owner, "patch", f"{base}/{target['id']}/", {"is_default": True})
        teams = {team["name"]: team for team in self.api(self.owner, "get", f"{base}/")["teams"]}
        for team in teams.values():
            unused = not team["member_ids"] and not team["project_ids"] and not team["director_ids"]
            if team["name"].lower() in BUILT_IN_DEPARTMENTS and unused:
                self.api(self.owner, "delete", f"{base}/{team['id']}/")
                self.track("EmptyDepartmentRemoved", True)

    # ------------------------------------------------------------------------------------------------- KPIs
    def kpi_months(self, spec):
        """First day of every month from the earliest seeded sprint up to this month."""
        starts = [start for project in spec["projects"] for _k, _n, start, _e, _d in project["sprints"]]
        month = month_bounds(self.day(min(starts)))[0]
        current = month_bounds(self.today)[0]
        months = []
        while month <= current:
            months.append(month)
            month = month_bounds(month_bounds(month)[1] + timedelta(days=1))[0]
        return months

    def rating_for(self, member_id, dimension_key, scale):
        person = self.keys_by_id.get(member_id)
        quality, collaboration = data.RATINGS.get(person, (80, 80))
        wanted = collaboration if dimension_key == "collaboration" else quality
        return min(scale, key=lambda score: abs(score - wanted))

    def seed_ratings(self, workspace, month):
        """
        Each teamspace lead rates their members and each department director rates the lead, on the teamspace's
        rating panel, once per month. Ratings for a month that has ended are dated at its end, when the review was
        due; only that timestamp, which the API sets itself, is adjusted. Returns how many ratings were given.
        """
        month_end = month_bounds(month)[1]
        given = 0
        is_current = month == month_bounds(self.today)[0]
        review_day = timezone.make_aware(datetime.combine(month_end, datetime.min.time()) + timedelta(hours=17))
        teams = (
            ProjectTeam.objects.filter(project__workspace=workspace, lead__isnull=False)
            .select_related("global_team", "lead", "project")
            .prefetch_related("global_team__directors")
        )
        for team in teams:
            evaluators = [team.lead]
            # the first of its directors rates the lead (the first rating of a cycle is the one that counts)
            directors = list(team.global_team.directors.order_by("first_name")) if team.global_team else []
            if directors:
                evaluators.append(directors[0])
            url = f"workspaces/{workspace.slug}/projects/{team.project_id}/teams/{team.id}/kpi/ratings/"
            for evaluator in evaluators:
                panel = self.api(evaluator, "get", url)
                scale = [option["score"] for option in panel["rating_scale"]]
                items = []
                for member in panel["members"]:
                    if not member["can_rate"]:
                        continue
                    done = KPIMemberRating.objects.filter(
                        team=team,
                        ratee_id=member["member_id"],
                        rater=evaluator,
                        rated_at__date__gte=month,
                        rated_at__date__lte=month_end,
                    ).exists()
                    self.track("Rating", not done)
                    if done:
                        continue
                    items += [
                        {
                            "member_id": member["member_id"],
                            "dimension_key": dimension["key"],
                            "score": self.rating_for(member["member_id"], dimension["key"], scale),
                        }
                        for dimension in panel["rating_dimensions"]
                    ]
                if not items:
                    continue
                before = timezone.now()
                self.api(evaluator, "post", url, {"ratings": items})
                given += len(items)
                if not is_current:
                    KPIMemberRating.objects.filter(team=team, rater=evaluator, rated_at__gte=before).update(
                        rated_at=review_day
                    )
        return given

    def calculate(self, workspace, month):
        """Start the KPI calculation for `month` as the admin's Recalculate button does, and wait for it."""
        deadline = time.monotonic() + CALCULATION_TIMEOUT
        while True:
            response = self.api(
                self.owner,
                "post",
                f"workspaces/{workspace.slug}/kpi/calculation/",
                {"month": month.isoformat()},
                ok=(202, 409),
            )
            # a busy workspace answers 409 with the lock it is waiting on; a started run answers with the run
            if "lock" not in response:
                break
            if time.monotonic() > deadline:
                raise CommandError(f"Another KPI calculation kept {workspace.slug} busy: {response['error']}")
            time.sleep(3)
        while True:
            run = KPICalculationRun.objects.get(pk=response["id"])
            if run.status == KPICalculationStatus.SUCCEEDED:
                self.track("KPICalculation", True)
                return run
            if run.status == KPICalculationStatus.FAILED:
                raise CommandError(f"The KPI calculation for {month:%B %Y} failed: {run.error}")
            if time.monotonic() > deadline:
                raise CommandError(
                    f"The KPI calculation for {month:%B %Y} is still running after {CALCULATION_TIMEOUT} s; "
                    "is the background worker running (docs/scripts/run.sh)?"
                )
            time.sleep(2)

    def seed_performance(self, workspace, spec):
        """
        Ratings, then a calculation for every month with seeded work whose latest calculation is older than the
        newest rating or work item change, so the scores always reflect the current data.
        """
        self.keys_by_id = {str(user.id): key for key, user in self.users.items()}
        months = self.kpi_months(spec)
        for month in months:
            self.seed_ratings(workspace, month)
        newest_input = max(
            filter(
                None,
                [
                    KPIMemberRating.objects.filter(workspace=workspace).aggregate(at=Max("created_at"))["at"],
                    Issue.objects.filter(workspace=workspace).aggregate(at=Max("updated_at"))["at"],
                ],
            ),
            default=None,
        )
        for month in months:
            latest = (
                KPICalculationRun.objects.filter(
                    workspace=workspace, period_start=month, status=KPICalculationStatus.SUCCEEDED
                )
                .order_by("-finished_at")
                .first()
            )
            if latest and (newest_input is None or latest.finished_at >= newest_input):
                self.track("KPICalculation", False)
                continue
            self.calculate(workspace, month)
