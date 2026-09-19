FROM node:22-bookworm-slim AS build

RUN npm install -g pnpm@10

WORKDIR /app

COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY . .
ARG INAT_AUTH_URL=https://iam.truwrk.com
ENV INAT_AUTH_URL=${INAT_AUTH_URL}
RUN pnpm build

FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
