package com.classiverse.backend.domain.user.jwt;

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

    // 기존 발급분에는 jti가 없으므로 검증 시 필수로 요구하지 않는다.
    public Long requireRefreshUserId(String token) {
        if (token != null && !token.isBlank()) {
            try {
                DecodedJWT jwt = verifier.verify(token);
                if ("REFRESH".equals(jwt.getClaim("type").asString()) && jwt.getExpiresAt() != null) {
                    return Long.valueOf(jwt.getSubject());
                }
            } catch (JWTVerificationException | NumberFormatException ignored) {
                // 인증 실패 응답에 토큰이나 상세 검증 오류를 포함하지 않는다.
            }
        }
        throw new IllegalArgumentException("유효하지 않은 리프레시 토큰입니다.");
    }

    public boolean isTokenValid(String token) {
        try {
            verifier.verify(token);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    public Long getUserId(String token) {
        DecodedJWT jwt = verifier.verify(token);
        return Long.valueOf(jwt.getSubject());
    }

    public String getTokenType(String token) {
        DecodedJWT jwt = verifier.verify(token);
        return jwt.getClaim("type").asString();
    }

    public LocalDateTime getExpiry(String token) {
        DecodedJWT jwt = verifier.verify(token);
        Date expiresAt = jwt.getExpiresAt();
        return expiresAt.toInstant()
                .atZone(ZoneId.systemDefault())
                .toLocalDateTime();
    }
}