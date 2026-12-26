package com.classiverse.backend.domain.user.exception;

public final class InvalidRefreshTokenException extends IllegalArgumentException {
    public InvalidRefreshTokenException() {
        super("유효하지 않은 리프레시 토큰입니다.");
    }
}
