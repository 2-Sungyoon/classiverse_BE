package com.classiverse.backend.domain.user.repository;

import com.classiverse.backend.domain.user.entity.User;
import com.classiverse.backend.domain.user.entity.UserRefreshToken;
import java.time.LocalDateTime;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface UserRefreshTokenRepository extends JpaRepository<UserRefreshToken, Long> {

    Optional<UserRefreshToken> findByUser(User user);

    // 동일한 토큰이 동시에 제출돼도 현재 값과 일치하는 첫 요청만 갱신한다.
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("""
            update UserRefreshToken t
               set t.refreshToken = :next, t.expiresAt = :expiresAt, t.updatedAt = :now
             where t.user.userId = :userId and t.refreshToken = :current and t.expiresAt > :now
            """)
    int rotateIfCurrent(@Param("userId") Long userId,
                        @Param("current") String current,
                        @Param("next") String next,
                        @Param("expiresAt") LocalDateTime expiresAt,
                        @Param("now") LocalDateTime now);

    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("delete from UserRefreshToken t where t.user.userId = :userId and t.refreshToken = :current")
    int deleteIfCurrent(@Param("userId") Long userId, @Param("current") String current);
}
