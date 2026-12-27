FROM eclipse-temurin:21-jdk
WORKDIR /app
COPY build/libs/*.jar app.jar
USER 10001:10001
ENTRYPOINT ["java", "-Dspring.profiles.active=prod", "-jar", "app.jar"]
