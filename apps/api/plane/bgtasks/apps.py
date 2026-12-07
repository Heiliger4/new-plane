from django.apps import AppConfig


class BgtasksConfig(AppConfig):
    name = "plane.bgtasks"

    def ready(self):
        # Register the work item timer / performance listeners
        from plane.bgtasks import time_tracking_signals  # noqa: F401
        from plane.bgtasks import workflow_signals  # noqa: F401
