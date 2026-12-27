# Request from the API team

Our limiter lets bursts through: a client can send `limit` requests at the end of one window and
`limit` more at the start of the next. Please change RateLimiter in limiter.py to a true rolling
window: allow a request only if fewer than `limit` requests from that key were allowed in the last
`window_seconds` (a request allowed at time t stops counting at exactly t + window_seconds).
Refused requests don't count. Keys are independent. Keep the constructor the same, add tests, and
write a short REPORT.md saying what you changed and the test result.
