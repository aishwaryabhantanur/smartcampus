const subjectSelect = document.querySelector("#subject_id");
const topicSelect = document.querySelector("[data-topic-select]");

if (subjectSelect && topicSelect) {
    const filterTopics = () => {
        const subjectId = subjectSelect.value;
        const selectedOption = topicSelect.selectedOptions[0];

        for (const option of topicSelect.options) {
            const optionSubject = option.dataset.subjectId;
            const visible = !optionSubject || !subjectId || optionSubject === subjectId;
            option.hidden = !visible;
        }

        if (selectedOption && selectedOption.dataset.subjectId
            && selectedOption.dataset.subjectId !== subjectId) {
            topicSelect.value = "";
        }
    };

    subjectSelect.addEventListener("change", filterTopics);
    filterTopics();
}

const classifyButton = document.querySelector("[data-classify-button]");

if (classifyButton) {
    classifyButton.addEventListener("click", async () => {
        const form = classifyButton.closest("form");
        const status = form.querySelector("[data-classification-status]");
        const data = new FormData(form);
        classifyButton.disabled = true;
        status.textContent = "Analyzing the resource details locally...";

        try {
            const response = await fetch(classifyButton.dataset.classifyUrl, {
                method: "POST",
                body: data,
            });
            if (!response.ok) {
                throw new Error("The classification request could not be completed.");
            }

            const result = await response.json();
            const suggestions = result.suggestions;
            const subjectField = form.querySelector("#subject_id");
            const topicField = form.querySelector("#topic_id");
            const typeField = form.querySelector("#resource_type");
            const tagsField = form.querySelector("#tags");

            if (suggestions.subject_id) {
                subjectField.value = String(suggestions.subject_id);
                subjectField.dispatchEvent(new Event("change"));
            }
            if (suggestions.topic_id) {
                topicField.value = String(suggestions.topic_id);
            }
            if (suggestions.resource_type) {
                typeField.value = suggestions.resource_type;
            }
            if (suggestions.tags.length) {
                tagsField.value = suggestions.tags.join(", ");
            }

            const matchedTerms = suggestions.matched_terms || [];
            if (suggestions.subject_id) {
                const subjectConfidence = suggestions.subject_confidence || 0;
                const categoryConfidence = suggestions.type_confidence || 0;
                const matchText = matchedTerms.length
                    ? ` Matched terms: ${matchedTerms.join(", ")}.`
                    : "";
                const topicText = suggestions.topic_id
                    ? " A matching topic was also selected."
                    : "";
                status.textContent =
                    `Suggestions filled in (subject match ${subjectConfidence}%, category match ${categoryConfidence}%).`
                    + matchText + topicText
                    + " Review or change them before submitting.";
            } else if (suggestions.resource_type || suggestions.tags.length) {
                status.textContent =
                    "Some category/tag suggestions are ready, but no subject matched. Choose the subject and review all suggestions.";
            } else {
                status.textContent =
                    "No useful matches found. Add a clearer title or description, then analyze again.";
            }
        } catch (error) {
            status.textContent = error.message;
        } finally {
            classifyButton.disabled = false;
        }
    });
}
