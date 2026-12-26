package com.classiverse.backend.domain.user.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

import com.classiverse.backend.domain.common.YnType;
import com.classiverse.backend.domain.user.entity.User;
import com.classiverse.backend.domain.user.entity.UserRefreshToken;
import com.classiverse.backend.domain.user.jwt.JwtProvider;
import com.classiverse.backend.domain.user.repository.UserRefreshTokenRepository;
import com.classiverse.backend.domain.user.repository.UserRepository;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicLong;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.autoconfigure.web.servlet.MockMvcPrint;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;

@SpringBootTest
@AutoConfigureMockMvc(print = MockMvcPrint.NONE)
class RefreshSessionTest {
    private static final AtomicLong SEQUENCE = new AtomicLong(100);
    @Autowired AuthService auth;
    @Autowired JwtProvider jwt;
    @Autowired UserRepository users;
    @Autowired UserRefreshTokenRepository sessions;
    @Autowired MockMvc mvc;
    @Autowired ObjectMapper mapper;
    private User user;
    private String initial;

    @BeforeEach
    void seed() {
        long id = SEQUENCE.incrementAndGet();
        user = users.save(new User("테스트" + id, YnType.Y, YnType.N, id, null));
        initial = jwt.generateRefreshToken(user);
        sessions.save(new UserRefreshToken(user, initial, jwt.getExpiry(initial)));
    }

    @Test
    void concurrentRefreshOnlyReturnsOneUsableToken() throws Exception {
        var start = new CyclicBarrier(8);
        var pool = Executors.newFixedThreadPool(8);
        try {
            List<Future<String>> requests = new ArrayList<>();
            for (int i = 0; i < 8; i++) {
                requests.add(pool.submit(() -> {
                    start.await(5, TimeUnit.SECONDS);
                    try {
                        return auth.refreshToken(initial).getRefreshToken();
                    } catch (IllegalArgumentException rejected) {
                        return null;
                    }
                }));
            }
            List<String> issued = new ArrayList<>();
            for (var request : requests) {
                var token = request.get(10, TimeUnit.SECONDS);
                if (token != null) issued.add(token);
            }
            assertThat(issued.size()).isOne();
            assertThat(sessions.findByUser(user).orElseThrow().getRefreshToken().equals(issued.get(0))).isTrue();
            assertThatThrownBy(() -> auth.refreshToken(initial)).isInstanceOf(IllegalArgumentException.class);
            assertThat(auth.refreshToken(issued.get(0)).getNickname()).isEqualTo(user.getNickname());
        } finally {
            pool.shutdownNow();
        }
    }

    @Test
    void staleLogoutCannotDeleteTheCurrentSession() throws Exception {
        var bytes = mvc.perform(request("refresh", initial)).andExpect(status().isOk())
                .andExpect(jsonPath("$.accessToken").isString())
                .andExpect(jsonPath("$.nickname").value(user.getNickname()))
                .andReturn().getResponse().getContentAsByteArray();
        String next = mapper.readTree(bytes).get("refreshToken").asText();

        mvc.perform(request("logout", initial)).andExpect(status().isNoContent());
        mvc.perform(request("refresh", initial)).andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.message").value("유효하지 않은 리프레시 토큰입니다."));
        assertThat(sessions.findByUser(user).orElseThrow().getRefreshToken().equals(next)).isTrue();
        mvc.perform(request("logout", next)).andExpect(status().isNoContent());
        mvc.perform(request("logout", next)).andExpect(status().isNoContent());
        assertThat(sessions.findByUser(user)).isEmpty();
        mvc.perform(request("refresh", next)).andExpect(status().isBadRequest());
    }

    @Test
    void databaseExpirationIsCheckedDuringRotation() {
        var session = sessions.findByUser(user).orElseThrow();
        session.updateToken(initial, LocalDateTime.now().minusMinutes(1));
        sessions.save(session);
        assertThatThrownBy(() -> auth.refreshToken(initial)).isInstanceOf(IllegalArgumentException.class);
        assertThat(sessions.findByUser(user).orElseThrow().getRefreshToken().equals(initial)).isTrue();
    }

    @Test
    void wrongSessionOwnerCannotRotateOrDelete() {
        var other = users.save(new User("다른사용자", YnType.Y, YnType.N, 9001L, null));
        String foreign = jwt.generateRefreshToken(other);
        var session = sessions.findByUser(user).orElseThrow();
        session.updateToken(foreign, jwt.getExpiry(foreign));
        sessions.save(session);
        assertThatThrownBy(() -> auth.refreshToken(foreign)).isInstanceOf(IllegalArgumentException.class);
        auth.logout(foreign);
        assertThat(sessions.findByUser(user)).isPresent();
    }

    @Test
    void developmentLoginHasNoHttpRoute() throws Exception {
        mvc.perform(get("/api/auth/dev/login")).andExpect(status().isNotFound());
        mvc.perform(post("/api/auth/dev/login")).andExpect(status().isNotFound());
    }

    private MockHttpServletRequestBuilder request(String path, String token) throws Exception {
        return post("/api/auth/" + path).contentType("application/json")
                .content(mapper.writeValueAsBytes(Map.of("refreshToken", token)));
    }
}
