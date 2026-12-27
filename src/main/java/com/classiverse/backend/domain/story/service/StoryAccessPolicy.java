package com.classiverse.backend.domain.story.service;

import com.classiverse.backend.domain.common.YnType;
import com.classiverse.backend.domain.story.entity.Story;
import com.classiverse.backend.domain.unlock.repository.UserStoryUnlockRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.stereotype.Component;

import java.util.function.BooleanSupplier;

@Component
@RequiredArgsConstructor
public class StoryAccessPolicy {
    private final UserStoryUnlockRepository unlocks;

    // 목록에서는 미리 읽은 집합을 재사용하고, 단건 요청은 후반 회차에서만 DB를 확인한다.
    boolean canRead(Story story, BooleanSupplier hasUnlock) {
        return story.getEpisodeNum() <= 3 || hasUnlock.getAsBoolean();
    }

    public void requireOpen(Story story, Long userId) {
        if (userId == null || !canRead(story, () ->
                unlocks.existsByUser_UserIdAndStory_StoryIdAndUnlocked(userId, story.getStoryId(), YnType.Y))) {
            throw new AccessDeniedException("이전 회차를 먼저 완료해 주세요.");
        }
    }
}
