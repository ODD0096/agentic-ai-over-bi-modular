# Live collaboration server for ECL Narrator pages (Hocuspocus over WebSocket).
FROM node:22-alpine
WORKDIR /app
ENV NODE_ENV=production
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund
COPY server.mjs ./
USER node
EXPOSE 1234
CMD ["node", "server.mjs"]
