# Django imports
from django.middleware.gzip import GZipMiddleware

# answers sent piece by piece (Griffin's live answer): gzip holds small pieces back until it has a block to send
UNCOMPRESSED_STREAMS = ("application/x-ndjson", "text/event-stream")


class StreamFriendlyGZipMiddleware(GZipMiddleware):
    """Django's gzip middleware, except for responses meant to be read as they arrive."""

    def process_response(self, request, response):
        if response.streaming and response.get("Content-Type", "").startswith(UNCOMPRESSED_STREAMS):
            return response
        return super().process_response(request, response)
