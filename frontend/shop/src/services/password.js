export function validNewPassword(value) {
  return Array.from(value).length >= 8 && Array.from(value).length <= 128 &&
    /[A-Za-z]/.test(value) && Array.from(value).some(character =>
      character.charCodeAt(0) < 128 && /[^A-Za-z0-9\s]/.test(character))
}
