package com.classiverse.backend.domain.user.service;

import com.classiverse.backend.domain.user.exception.InvalidRefreshTokenException;

import com.classiverse.backend.config.KakaoOAuthProperties;
import com.classiverse.backend.domain.common.YnType;
import com.classiverse.backend.domain.user.dto.UserAuthDto;
import com.classiverse.backend.domain.user.entity.User;
import com.classiverse.backend.domain.user.entity.UserRefreshToken;
import com.classiverse.backend.domain.user.jwt.JwtProvider;
import com.classiverse.backend.domain.user.repository.UserRefreshTokenRepository;
import com.classiverse.backend.domain.user.repository.UserRepository;
// [추가] 카테고리 해제를 위한 임포트
import com.classiverse.backend.domain.category.repository.CategoryRepository;
import com.classiverse.backend.domain.unlock.repository.UserCategoryUnlockRepository;
import com.classiverse.backend.domain.unlock.entity.UserCategoryUnlock;

import java.time.LocalDateTime;
import java.util.Map;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.RestTemplate;
import java.util.List;
import java.util.Random;

@Service
@RequiredArgsConstructor
public class AuthService {

    private final KakaoOAuthProperties kakaoProps;
    private final RestTemplate restTemplate;
    private final UserRepository userRepository;
    private final UserRefreshTokenRepository userRefreshTokenRepository;
    private final JwtProvider jwtProvider;

    // [추가] 회원가입 시 1번 카테고리 자동 해제를 위해 필요
    private final CategoryRepository categoryRepository;
    private final UserCategoryUnlockRepository userCategoryUnlockRepository;

    private static final List<String> RANDOM_PROFILE_IMAGES = List.of(
            "https://classiverse-storage.s3.ap-northeast-2.amazonaws.com/profile_1.png",
            "https://classiverse-storage.s3.ap-northeast-2.amazonaws.com/profile_2.png",
            "https://classiverse-storage.s3.ap-northeast-2.amazonaws.com/profile_3.png",
            "https://classiverse-storage.s3.ap-northeast-2.amazonaws.com/profile_4.png"
    );

    private final Random random = new Random();

    // 카카오 콜백: code 로 토큰 요청 → 유저 정보 조회 → 우리 서비스 로그인/회원가입 처리
    @Transactional // 트랜잭션 보장
    public UserAuthDto.AuthResponse loginWithKakao(String code) {
        // 1) 인가코드로 카카오 토큰 발급
        KakaoTokenResponse tokenResponse = requestKakaoToken(code);

        // 2) 액세스 토큰으로 카카오 유저 정보 조회
        KakaoUserResponse userResponse = requestKakaoUser(tokenResponse.getAccessToken());

        Long kakaoUserId = userResponse.getId();

        // 3) 우리 서비스 User 조회 또는 생성
        User user = userRepository.findByKakaoUserId(kakaoUserId)
                .orElseGet(() -> createUserFromKakao(userResponse));

        // 4) JWT access / refresh 토큰 발급
        String accessToken = jwtProvider.generateAccessToken(user);
        String refreshToken = jwtProvider.generateRefreshToken(user);
        LocalDateTime refreshExpiresAt = jwtProvider.getExpiry(refreshToken);

        // 5) 리프레시 토큰을 DB에 저장(있으면 업데이트, 없으면 생성)
        userRefreshTokenRepository.findByUser(user)
                .ifPresentOrElse(
                        entity -> {
                            entity.updateToken(refreshToken, refreshExpiresAt);
                            userRefreshTokenRepository.save(entity);
                        },
                        () -> userRefreshTokenRepository.save(
                                new UserRefreshToken(user, refreshToken, refreshExpiresAt)
                        )
                );

        return new UserAuthDto.AuthResponse(accessToken, refreshToken, user.getNickname());
    }

    // 리프레시 토큰으로 액세스 토큰 재발급
    @Transactional
    public UserAuthDto.AuthResponse refreshToken(String refreshToken) {
        Long userId = jwtProvider.requireRefreshUserId(refreshToken);
        User user = userRepository.findById(userId)
                .orElseThrow(InvalidRefreshTokenException::new);

        String next = jwtProvider.generateRefreshToken(user);
        int changed = userRefreshTokenRepository.rotateIfCurrent(
                userId, refreshToken, next, jwtProvider.getExpiry(next), LocalDateTime.now());
        if (changed != 1) {
            throw new InvalidRefreshTokenException();
        }

        return new UserAuthDto.AuthResponse(jwtProvider.generateAccessToken(user), next, user.getNickname());
    }

    @Transactional
    public void logout(String refreshToken) {
        Long userId = jwtProvider.requireRefreshUserId(refreshToken);
        // 교체된 토큰의 로그아웃 요청은 새 세션을 지우지 않고 기존처럼 204로 끝낸다.
        userRefreshTokenRepository.deleteIfCurrent(userId, refreshToken);
    }

    private KakaoTokenResponse requestKakaoToken(String code) {
        MultiValueMap<String, String> params = new LinkedMultiValueMap<>();
        params.add("grant_type", "authorization_code");
        params.add("client_id", kakaoProps.getClientId());
        params.add("client_secret", kakaoProps.getClientSecret());
        params.add("redirect_uri", kakaoProps.getRedirectUri());
        params.add("code", code);

        KakaoTokenResponse response = restTemplate.postForObject(
                kakaoProps.getTokenUri(),
                params,
                KakaoTokenResponse.class
        );

        if (response == null || response.getAccessToken() == null) {
            throw new IllegalStateException("카카오 토큰 발급에 실패했습니다.");
        }
        return response;
    }

    private KakaoUserResponse requestKakaoUser(String accessToken) {
        String url = kakaoProps.getUserInfoUri() + "?secure_resource=true";

        org.springframework.http.HttpHeaders headers = new org.springframework.http.HttpHeaders();
        headers.set("Authorization", "Bearer " + accessToken);

        org.springframework.http.HttpEntity<Void> entity =
                new org.springframework.http.HttpEntity<>(headers);

        org.springframework.http.ResponseEntity<KakaoUserResponse> response =
                restTemplate.exchange(url,
                        org.springframework.http.HttpMethod.GET,
                        entity,
                        KakaoUserResponse.class);

        if (!response.getStatusCode().is2xxSuccessful() || response.getBody() == null) {
            throw new IllegalStateException("카카오 사용자 정보 조회에 실패했습니다.");
        }

        return response.getBody();
    }

    private User createUserFromKakao(KakaoUserResponse kakaoUser) {
        Long kakaoUserId = kakaoUser.getId();
        String tempNickname = "클라시버스 유저_" + kakaoUserId;

        int randomIndex = random.nextInt(RANDOM_PROFILE_IMAGES.size());
        String selectedImage = RANDOM_PROFILE_IMAGES.get(randomIndex);

        User user = new User(
                tempNickname,
                YnType.Y,
                YnType.N,
                kakaoUserId,
                selectedImage
        );
        User savedUser = userRepository.save(user);

        // 1번 카테고리(오만과 편견) 무조건 해제
        createDefaultCategoryUnlock(savedUser);

        return savedUser;
    }

    // 1번 카테고리 해제 헬퍼 메서드
    private void createDefaultCategoryUnlock(User user) {
        try {
            // 1L = 오만과 편견(첫 번째 성운)
            categoryRepository.findById(1L).ifPresent(firstCategory -> {
                UserCategoryUnlock defaultUnlock = new UserCategoryUnlock(
                        user,
                        firstCategory,
                        YnType.Y // 잠금 해제
                );
                userCategoryUnlockRepository.save(defaultUnlock);
            });
        } catch (Exception e) {
            // 카테고리 데이터가 없는 경우 등 예외 처리 (로그만 남김)
            System.err.println("기본 카테고리 해제 실패: " + e.getClass().getSimpleName());
        }
    }

    // 카카오 응답 DTO

    @lombok.Getter
    @lombok.NoArgsConstructor
    public static class KakaoTokenResponse {
        @com.fasterxml.jackson.annotation.JsonProperty("access_token")
        private String accessToken;

        @com.fasterxml.jackson.annotation.JsonProperty("refresh_token")
        private String refreshToken;

        @com.fasterxml.jackson.annotation.JsonProperty("token_type")
        private String tokenType;

        @com.fasterxml.jackson.annotation.JsonProperty("expires_in")
        private Integer expiresIn;

        @com.fasterxml.jackson.annotation.JsonProperty("scope")
        private String scope;
    }

    @lombok.Getter
    @lombok.NoArgsConstructor
    public static class KakaoUserResponse {
        private Long id;

        @com.fasterxml.jackson.annotation.JsonProperty("kakao_account")
        private Map<String, Object> kakaoAccount;
    }
}
