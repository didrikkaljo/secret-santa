/* Remarks about the people playing, for the big screen's narrator. Copy this file to family-lines.js and write your
   own: that file is never committed, since it is about real people.

   The key is the player's name in lower case. Each list is optional:
     steals  when they go for someone's gift      robbed  when someone goes for theirs
     wins    when they win a duel                 loses   when they lose one
     quick   when they are first with the right answer to a snabbfråga
     against when they and one named other meet in a steal, whoever started it: {lukas: ['...']}
   The narrator says what happened first ("Stina vill ha Lukas paket."), then one remark.
   {me} is the person the remark is about and {other} the one they are up against ({other}s is the genitive). */
window.FamilyLines = {
  stina: {
    steals: ['Hon har räknat på det här i ett kalkylark.'],
    robbed: ['{other}, hon för bok över sådant här.'],
    wins: ['Obesegrad sedan 2009, och det märks.'],
    loses: ['Det här kommer inte med i kalkylarket.'],
    quick: ['Revisorer räknar fort.'],
    against: {lukas: ['Stina mot Lukas. Det här har pågått sedan 2009.']},
  },
  lukas: {
    steals: ['Han vaknade för det här.'],
    loses: ['Nu kan han somna om i soffan, {me}.'],
  },
};
