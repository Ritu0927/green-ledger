import schema from "./intake.json";
export const clientSurveySections = schema.map((section) => ({
  ...section,
  questions: section.questions.map((question) =>
    question.when
      ? {
          ...question,
          showWhen: (answers) =>
            question.when.some((id) => answers[id] === "yes"),
        }
      : question,
  ),
}));

export function getVisibleQuestions(section, answers) {
  return section.questions.filter((question) =>
    question.showWhen ? question.showWhen(answers) : true,
  );
}

export function countCompletedSurveySections(answers) {
  return clientSurveySections.filter((section) => {
    const visibleQuestions = getVisibleQuestions(section, answers);
    return (
      visibleQuestions.length > 0 &&
      visibleQuestions.every((question) => {
        const value = answers[question.id];
        return (
          value !== undefined && value !== null && String(value).trim() !== ""
        );
      })
    );
  }).length;
}

export function getSurveyQuestionLabel(questionId) {
  for (const section of clientSurveySections) {
    const question = section.questions.find((item) => item.id === questionId);
    if (question) {
      return question.label;
    }
  }

  return questionId;
}
