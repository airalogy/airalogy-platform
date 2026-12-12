# Selected only for an unchanged runtime from a verified ancestor release.
# No filesystem instruction: retain every original compressed layer.
ARG RUNTIME_BASE
FROM ${RUNTIME_BASE}
ARG RUNTIME_BASE
ARG PLATFORM_VERSION
ARG GIT_COMMIT
ARG GIT_TAG
ARG BUILD_TIME
ARG BUILD_DIRTY=false
LABEL org.opencontainers.image.version="$PLATFORM_VERSION" \
      org.opencontainers.image.revision="$GIT_COMMIT" \
      io.airalogy.runtime.base="$RUNTIME_BASE"
ENV PLATFORM_VERSION=$PLATFORM_VERSION GIT_COMMIT=$GIT_COMMIT GIT_TAG=$GIT_TAG \
    BUILD_TIME=$BUILD_TIME BUILD_DIRTY=$BUILD_DIRTY
