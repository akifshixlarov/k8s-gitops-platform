from prometheus_client import Counter, Histogram

# Defined at module level so repeated create_app() calls in tests do not
# re-register collectors in the default Prometheus registry.
REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total HTTP requests processed",
    ["method", "endpoint", "status"],
)

REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint", "status"],
)

REDIRECT_COUNT = Counter(
    "url_shortener_redirects_total",
    "Total number of short URL redirects",
)
