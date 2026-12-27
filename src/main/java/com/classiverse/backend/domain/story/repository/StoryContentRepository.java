package com.classiverse.backend.domain.story.repository;

import com.classiverse.backend.domain.story.entity.StoryContent;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.Optional;
import java.util.List;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

@Repository
public interface StoryContentRepository extends JpaRepository<StoryContent, Long> {

    // (기존) 다음 페이지 찾기
    Optional<StoryContent> findFirstByStory_StoryIdAndCharacter_CharIdAndSeqGreaterThanOrderBySeqAsc(
            Long storyId, Long charId, Integer seq
    );

    interface FirstContent {
        Long getCharacterId();
        Long getFirstId();
    }

    // 페이지 ID 순서가 장면 순서와 다를 수 있다. 같은 순번일 때만 가장 작은 ID를 택한다.
    @Query("""
            select c.character.charId as characterId, min(c.contentId) as firstId
            from StoryContent c
            where c.story.storyId = :storyId and (c.character.charId, c.seq) in (
                select p.character.charId, min(p.seq) from StoryContent p
                where p.story.storyId = :storyId group by p.character.charId
            )
            group by c.character.charId
            """)
    List<FirstContent> findFirstContentIds(@Param("storyId") Long storyId);
}
