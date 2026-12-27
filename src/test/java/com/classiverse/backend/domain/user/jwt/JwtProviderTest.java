package com.classiverse.backend.domain.user.jwt;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.auth0.jwt.JWT;
import com.auth0.jwt.algorithms.Algorithm;
import com.classiverse.backend.config.JwtProperties;
import com.classiverse.backend.domain.common.YnType;
import com.classiverse.backend.domain.user.entity.User;
import java.time.Instant;
import java.util.HashSet;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;

class JwtProviderTest {
    private final String secret = UUID.randomUUID().toString();
    private final User user = new User("테스트", YnType.Y, YnType.N, 41L, null);
    private JwtProvider provider;

    @BeforeEach
    void setUp() {
        ReflectionTestUtils.setField(user, "userId", 17L);
        JwtProperties properties = new JwtProperties();
        properties.setSecret(secret);
        properties.setAccessTokenValidity(60_000);
        properties.setRefreshTokenValidity(3_600_000);
        provider = new JwtProvider(properties);
        provider.init();
    }

    @Test
    void sameSecondRefreshTokensHaveDistinctIdentifiers() {
        var ids = new HashSet<String>();
        var issued = new HashSet<Instant>();
        for (int i = 0; i < 5; i++) {
            String token = provider.generateRefreshToken(user);
            assertThat(provider.requireRefreshUserId(token)).isEqualTo(17L);
            var decoded = JWT.decode(token);
            issued.add(decoded.getIssuedAtAsInstant());
            ids.add(decoded.getId());
        }
        assertThat(issued).hasSizeLessThan(5);
        assertThat(ids).hasSize(5).doesNotContainNull();
    }

    @Test
    void previouslyIssuedRefreshTokenStillWorksWithoutJti() {
        String legacy = JWT.create().withSubject("17").withClaim("type", "REFRESH")
                .withExpiresAt(Instant.now().plusSeconds(60)).sign(Algorithm.HMAC256(secret));
        assertThat(provider.requireRefreshUserId(legacy)).isEqualTo(17L);
    }

    @Test
    void invalidRefreshClaimsProduceTheSamePublicError() {
        String expired = JWT.create().withSubject("17").withClaim("type", "REFRESH")
                .withExpiresAt(Instant.now().minusSeconds(60)).sign(Algorithm.HMAC256(secret));
        String noExpiry = JWT.create().withSubject("17").withClaim("type", "REFRESH")
                .sign(Algorithm.HMAC256(secret));
        for (String token : new String[]{null, "", "invalid", provider.generateAccessToken(user), expired, noExpiry}) {
            assertThatThrownBy(() -> provider.requireRefreshUserId(token))
                    .isInstanceOf(IllegalArgumentException.class)
                    .hasMessage("유효하지 않은 리프레시 토큰입니다.");
        }
    }

    @Test
    void onlyVerifiedAccessTokensCanLoadTheUser() {
        assertThat(provider.accessUserId(provider.generateAccessToken(user))).contains(17L);
        assertThat(provider.accessUserId(provider.generateRefreshToken(user))).isEmpty();
        assertThat(provider.accessUserId("invalid")).isEmpty();
        String noExpiry = JWT.create().withSubject("17").withClaim("type", "ACCESS")
                .sign(Algorithm.HMAC256(secret));
        assertThat(provider.accessUserId(noExpiry)).isEmpty();
    }
}
