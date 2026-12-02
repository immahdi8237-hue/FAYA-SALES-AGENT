# FAYA Sales Agent — frontend image (Next.js 14, Persian RTL dashboard)
# Multi-stage build. The runner copies the full build output so it works with or
# without `output: "standalone"` in next.config.mjs.

# --- 1. Dependencies --------------------------------------------------------
FROM node:20-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

# --- 2. Build ---------------------------------------------------------------
FROM node:20-alpine AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
# NEXT_PUBLIC_* values are inlined at build time — pass the browser-facing API URL.
ARG NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL \
    NEXT_TELEMETRY_DISABLED=1
RUN npm run build

# --- 3. Runtime -------------------------------------------------------------
FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0

# Run as a non-root user
RUN addgroup -S nodejs && adduser -S nextjs -G nodejs

# Copy the built application (includes .next, node_modules, public if present)
COPY --from=builder --chown=nextjs:nodejs /app ./
USER nextjs

EXPOSE 3000
CMD ["npm", "start"]
