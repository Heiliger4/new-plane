# Telegram's official Bot API server (https://github.com/tdlib/telegram-bot-api), built from a pinned commit.
# It talks to Telegram's data centres directly (MTProto), so the bot works on networks that block api.telegram.org.
# Needs TELEGRAM_API_ID and TELEGRAM_API_HASH (https://my.telegram.org, "API development tools") in its environment.
# It has no authentication of its own: publish it only on localhost or an internal network.
FROM alpine:3.22 AS build
RUN apk add --no-cache alpine-sdk linux-headers git zlib-dev openssl-dev gperf cmake
ARG SOURCE_REVISION=e3e9dd8e5b3d7ab8537cd5a10dc31d5ffa8f82d1
ARG BUILD_JOBS=2
RUN git clone https://github.com/tdlib/telegram-bot-api.git /src \
    && cd /src && git checkout "$SOURCE_REVISION" && git submodule update --init --recursive
WORKDIR /src/build
RUN cmake -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX:PATH=/usr/local .. \
    && cmake --build . --target install -j "$BUILD_JOBS" \
    && strip /usr/local/bin/telegram-bot-api

FROM alpine:3.22
RUN apk add --no-cache libstdc++ openssl zlib wget \
    && addgroup -S botapi && adduser -S -G botapi -h /var/lib/telegram-bot-api botapi \
    && mkdir -p /var/lib/telegram-bot-api && chown botapi:botapi /var/lib/telegram-bot-api
COPY --from=build /usr/local/bin/telegram-bot-api /usr/local/bin/telegram-bot-api
USER botapi
VOLUME ["/var/lib/telegram-bot-api"]
EXPOSE 8081
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8081/ ; [ $? -ne 4 ] || exit 1
ENTRYPOINT ["telegram-bot-api", "--http-port=8081", "--dir=/var/lib/telegram-bot-api", "--temp-dir=/tmp"]

# Which commit this image was built from (CI passes it), so a running image can be traced back to its source
ARG REVISION=unknown
LABEL org.opencontainers.image.title="eagleup-telegram-bot-api" \
      org.opencontainers.image.source="https://gitlab.com/pauloskidus48/eagleup" \
      org.opencontainers.image.revision="$REVISION"
