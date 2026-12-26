package com.classiverse.backend.domain.user.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

import lombok.AllArgsConstructor;
import lombok.Getter;
import lombok.NoArgsConstructor;

public class UserAuthDto {

    @Getter
    @AllArgsConstructor
    public static class AuthResponse {
        private String accessToken;
        private String refreshToken;
        private String nickname;
    }

    @Getter
    @NoArgsConstructor
    public static class RefreshTokenRequest {
        @NotBlank
        @Size(max = 4096)
        private String refreshToken;
    }
}
