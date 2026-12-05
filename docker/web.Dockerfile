# The Nuxt 4 page: built once, then served by Node on port 3100.
FROM node:24-alpine AS build
WORKDIR /web
COPY package.json package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi
COPY . .
RUN npm run build

FROM node:24-alpine
ENV NODE_ENV=production HOST=0.0.0.0 PORT=3100
WORKDIR /web
COPY --from=build --chown=node:node /web/.output ./.output
USER node
EXPOSE 3100
CMD ["node", ".output/server/index.mjs"]
