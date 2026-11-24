/* Put a question in the chat box without sending it (a click on a chart's data point): the reader can change it,
   then send it. The chat box listens for this. */

export const COMPOSE_EVENT = 'ff:compose';

export function compose(question: string) {
	window.dispatchEvent(new CustomEvent<string>(COMPOSE_EVENT, { detail: question }));
}
