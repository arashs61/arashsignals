"use strict";
const loginParameters = new URLSearchParams(location.search);
const loginError = document.getElementById("loginError");
if (loginParameters.has("error")) {
  loginError.style.display = "block";
  if (loginParameters.get("error") === "locked") {
    loginError.textContent = "تلاش‌های ناموفق زیاد بود؛ ده دقیقه بعد دوباره امتحان کنید.";
  } else if (loginParameters.get("error") === "expired") {
    loginError.textContent = window.ArashI18n?.language() === "en"
      ? "Your membership has expired. Please contact the administrator to renew access."
      : "اعتبار عضویت شما تمام شده است؛ برای تمدید دسترسی با مدیر تماس بگیرید.";
  }
}
if (loginParameters.has("registered")) {
  loginError.style.display = "block";
  loginError.style.color = "#24d3ad";
  loginError.style.borderColor = "#24d3ad";
  loginError.textContent = window.ArashI18n?.language() === "en"
    ? "Your account is active. Sign in with your username and password."
    : "حساب شما فعال شد؛ با نام کاربری و رمز عبور وارد شوید.";
}
