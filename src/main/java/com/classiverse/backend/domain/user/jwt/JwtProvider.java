package com.classiverse.backend.domain.user.jwt;

import com.classiverse.backend.domain.user.exception.InvalidRefreshTokenException;

import com.auth0.jwt.JWT;
import com.auth0.jwt.JWTVerifier;
import com.auth0.jwt.algorithms.Algorithm;
import com.auth0.jwt.exceptions.JWTVerificationException;
import com.auth0.jwt.interfaces.DecodedJWT;
import com.classiverse.backend.config.JwtProperties;
import com.classiverse.backend.domain.user.entity.User;
import jakarta.annotation.PostConstruct;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.Date;
import java.util.Optional;
import java.util.UUID;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

@Component
@RequiredArgsConstructor
public class JwtProvider {

    private final JwtProperties jwtProperties;

    private Algorithm algorithm;
    private JWTVerifier verifier;

    @PostConstruct
    void init() {
        // jwt.secret 을 기반으로 HMAC 서명 알고리즘 초기화
        this.algorithm = Algorithm.HMAC256(jwtProperties.getSecret());
        this.verifier = JWT.require(algorithm).build();
    }

    public String generateAccessToken(User user) {
        Instant now = Instant.now();
        Instant expiry = now.plusMillis(jwtProperties.getAccessTokenValidity());

        return JWT.create()
                .withSubject(String.valueOf(user.getUserId()))
                .withClaim("type", "ACCESS")
                .withClaim("kakaoUserId", user.getKakaoUserId())
                .withIssuedAt(Date.from(now))
                .withExpiresAt(Date.from(expiry))
                .sign(algorithm);
    }

    public String generateRefreshToken(User user) {
        Instant now = Instant.now();
        Instant expiry = now.plusMillis(jwtProperties.getRefreshTokenValidity());

        return JWT.create()
                .withSubject(String.valueOf(user.getUserId()))
                .withJWTId(UUID.randomUUID().toString())
                .withClaim("type", "REFRESH")
                .withClaim("kakaoUserId", user.getKakaoUserId())
                .withIssuedAt(Date.from(now))
                .withExpiresAt(Date.from(expiry))
                .sign(algorithm);
    }

    // 토큰 한 개는 한 번만 검증한다. 이전 발급분과 호환되도록 jti는 필수로 요구하지 않는다.
    private Optional<Long> verifiedSubject(String token, String type) {
        if (token == null || token.isBlank()) return Optional.empty();
        try {
            DecodedJWT jwt = verifier.verify(token);
            if (type.equals(jwt.getClaim("type").asString()) && jwt.getExpiresAt() != null) {
                return Optional.of(Long.valueOf(jwt.getSubject()));
            }
        } catch (JWTVerificationException | NumberFormatException ignored) {
            // 검증 실패 응답에는 토큰이나 상세 오류를 포함하지 않는다.
        }
        return Optional.empty();
    }

    public Long requireRefreshUserId(String token) {
        return verifiedSubject(token, "REFRESH")
                .orElseThrow(InvalidRefreshTokenException::new);
    }

    public Optional<Long> accessUserId(String token) {
        return verifiedSubject(token, "ACCESS");
    }

    public LocalDateTime getExpiry(String token) {
        DecodedJWT jwt = verifier.verify(token);
        Date expiresAt = jwt.getExpiresAt();
        return expiresAt.toInstant()
                .atZone(ZoneId.systemDefault())
                .toLocalDateTime();
    }
}
