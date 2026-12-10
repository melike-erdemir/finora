document.addEventListener("DOMContentLoaded", function () {

    // Tarih alanlarını bugünün tarihiyle doldur
    const dateInputs = document.querySelectorAll('input[type="date"]');

    const today = new Date();
    const localDate = new Date(
        today.getTime() - today.getTimezoneOffset() * 60000
    ).toISOString().slice(0, 10);

    dateInputs.forEach(function (input) {
        if (!input.value) {
            input.value = localDate;
        }
    });

    // Mobil menü dışına tıklanınca kapat
    document.addEventListener("click", function (event) {
        const sidebar = document.getElementById("sidebar");

        if (!sidebar) return;

        if (
            sidebar.classList.contains("open") &&
            !sidebar.contains(event.target) &&
            !event.target.closest(".menu-toggle")
        ) {
            sidebar.classList.remove("open");
        }
    });

})




