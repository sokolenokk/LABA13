FROM golang:1.22-alpine AS builder
WORKDIR /src
COPY go.mod ./
COPY go.sum* ./
RUN go mod download || true
COPY . .
RUN CGO_ENABLED=0 GOOS=linux go build -o /out/agent ./cmd/agent

FROM alpine:3.20
RUN apk add --no-cache ca-certificates && adduser -D -u 10001 agent
WORKDIR /app
COPY --from=builder /out/agent /app/agent
COPY configs /app/configs
USER agent
ENTRYPOINT ["/app/agent"]
