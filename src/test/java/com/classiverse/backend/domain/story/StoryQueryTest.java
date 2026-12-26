package com.classiverse.backend.domain.story;

import static org.assertj.core.api.Assertions.assertThat;

import com.classiverse.backend.domain.book.entity.Book;
import com.classiverse.backend.domain.category.entity.Category;
import com.classiverse.backend.domain.character.entity.StoryCharacter;
import com.classiverse.backend.domain.common.YnType;
import com.classiverse.backend.domain.story.dto.CharacterIntroDto;
import com.classiverse.backend.domain.story.entity.Story;
import com.classiverse.backend.domain.story.entity.StoryContent;
import com.classiverse.backend.domain.story.entity.StoryIntro;
import com.classiverse.backend.domain.story.service.StoryService;
import jakarta.persistence.EntityManager;
import java.util.ArrayList;
import java.util.List;
import java.time.LocalDateTime;
import com.classiverse.backend.domain.user.entity.User;
import com.classiverse.backend.domain.reading.entity.ReadingProgress;
import com.classiverse.backend.domain.reading.repository.ReadingProgressRepository;
import org.hibernate.SessionFactory;
import org.junit.jupiter.api.Test;
import org.springframework.beans.BeanUtils;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.transaction.annotation.Transactional;

@SpringBootTest(properties = "spring.jpa.properties.hibernate.generate_statistics=true")
@Transactional
class StoryQueryTest {
    @Autowired EntityManager em;
    @Autowired ReadingProgressRepository progress;
    @Autowired StoryService stories;

    private <T> T save(T entity) {
        em.persist(entity);
        return entity;
    }

    private Book book() {
        Category category = save(new Category("소설"));
        return save(new Book(category, "작품", "작가", "", "", new ArrayList<>()));
    }

    private StoryCharacter actor(Book book, String name) {
        return save(new StoryCharacter(book, name, "", "", "", ""));
    }

    private Long content(Story story, StoryCharacter actor, int sequence) {
        StoryContent entry = BeanUtils.instantiateClass(StoryContent.class);
        ReflectionTestUtils.setField(entry, "story", story);
        ReflectionTestUtils.setField(entry, "character", actor);
        ReflectionTestUtils.setField(entry, "seq", sequence);
        ReflectionTestUtils.setField(entry, "content", "장면");
        return save(entry).getContentId();
    }

    @Test
    void introductionQueryCountDoesNotGrowWithTheCast() {
        Book book = book();
        Story episode = save(new Story(book, 1, "첫 회차"));
        Story other = save(new Story(book, 2, "다른 회차"));
        List<Long> ids = new ArrayList<>();
        for (int i = 0; i < 6; i++) {
            var actor = actor(book, "인물" + i);
            save(new StoryIntro(episode, actor, "처음", "마지막", YnType.N));
            content(other, actor, 1);
            if (i == 5) {
                ids.add(null);
            } else {
                content(episode, actor, 8);
                ids.add(content(episode, actor, 2));
            }
        }
        em.flush();
        em.clear();
        var stats = em.getEntityManagerFactory().unwrap(SessionFactory.class).getStatistics();
        stats.clear();
        var result = stories.getStoryIntros(episode.getStoryId(), 12L).getIntroductions();
        assertThat(result).extracting(CharacterIntroDto::getFirstContentId).containsExactlyElementsOf(ids);
        assertThat(result).extracting(CharacterIntroDto::getCharacterName)
                .containsExactly("인물0", "인물1", "인물2", "인물3", "인물4", "인물5");
        assertThat(stats.getPrepareStatementCount()).isEqualTo(3);
    }

    @Test
    void countEachOpeningEpisodeOnceForTheSameBookAndReader() {
        var book = book();
        var another = book();
        var user = save(new User("독자", YnType.Y, YnType.N, 51L, null));
        var peer = save(new User("다른 독자", YnType.Y, YnType.N, 52L, null));
        var a = actor(book, "가");
        var b = actor(book, "나");
        var first = save(new Story(book, 1, "첫 회차"));
        var last = save(new Story(book, 3, "세 번째"));
        var now = LocalDateTime.now();
        save(new ReadingProgress(user, first, a, now));
        save(new ReadingProgress(user, first, b, now));
        save(new ReadingProgress(user, save(new Story(book, 2, "두 번째")), a, now));
        save(new ReadingProgress(user, save(new Story(book, 4, "네 번째")), b, now));
        save(new ReadingProgress(peer, last, a, now));
        save(new ReadingProgress(user, save(new Story(another, 3, "다른 작품")), actor(another, "다"), now));
        assertThat(progress.countOpeningEpisodes(user.getUserId(), book.getBookId())).isEqualTo(2);
        save(new ReadingProgress(user, last, b, now));
        assertThat(progress.countOpeningEpisodes(user.getUserId(), book.getBookId())).isEqualTo(3);
    }
}
