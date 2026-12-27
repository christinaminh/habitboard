import pytest

from habitboard.core.habits import Checkbox, Daily, Habit, Rule
from habitboard.core.reasons import Topic, find_topic
from tests.unit.test_encouragement import START


@pytest.mark.parametrize(
    ("name", "topic"),
    [
        ("Exercise", "exercise"),
        ("Go for a run", "exercise"),
        ("Walk the dog", "walking"),
        ("7,000 steps", "walking"),
        ("20 push-ups", "strength"),
        ("Stretch", "stretching"),
        ("Lights out by 9", "sleep"),
        ("Drink water", "water"),
        ("Eat vegetables", "produce"),
        ("No soda", "soft_drinks"),
        ("Take vitamins", "vitamins"),
        ("Brush teeth", "teeth"),
        ("Floss between teeth", "flossing"),
        ("Put on sunscreen", "sunscreen"),
        ("No smoking", "smoking"),
        ("READ 20 minutes", "reading"),
        ("Practice Spanish", "learning"),
        ("Homework", "learning"),
        ("Meditate", "meditation"),
        ("Gratitude journal", "gratitude"),
        ("No phone after 9", "phone"),
        ("Read, phone away", "phone"),
        ("Play outside", "nature"),
        ("Call grandma", "friends"),
        ("Practice guitar", "hobby"),
        ("Sing", "music"),
    ],
)
def test_finds_the_study_for_a_name(name: str, topic: str) -> None:
    assert find_topic(name) == topic


@pytest.mark.parametrize(
    "name",
    [
        "Water the plants",
        "Run the dishwasher",
        "Make the bed",
        "Test the smoke alarm",
        "Breathing exercises",
        "Get ready",
        "Read the news",
        "Take medicine",
        "Vitamin D",
        "Do the dishes",
        "",
    ],
)
def test_no_study_is_better_than_a_wrong_one(name: str) -> None:
    assert find_topic(name) is Topic.NONE


def test_the_chosen_topic_wins_over_the_name() -> None:
    rules = (Rule(START, Daily(), Checkbox()),)

    assert Habit(1, "Walk", 1, rules).study_topic is Topic.WALKING
    assert Habit(1, "Walk", 1, rules, topic=Topic.NATURE).study_topic is Topic.NATURE
    assert Habit(1, "Walk", 1, rules, topic=Topic.NONE).study_topic is Topic.NONE
