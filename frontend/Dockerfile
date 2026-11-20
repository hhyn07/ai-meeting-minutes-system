FROM node:20-alpine AS build
WORKDIR /app
# 依 package-lock.json 安裝確切版本（S0B-002），與本機、CI 相同
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
