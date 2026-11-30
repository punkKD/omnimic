// Who is logged in, plus the language list, shared by every screen.
export const state = { token: localStorage.getItem("om_token"), username: localStorage.getItem("om_user"), langs: [] };
