# Как запустить Pixel 11 Lab

[English version](START.md)

Открой [GitHub Releases](https://github.com/commywork9282-dotcom/Pixel11-Lab/releases)
и скачай `linux-x86_64.tar.gz` для Linux или `windows-wsl2-x86_64.zip` для
Windows. QEMU и lz4 уже в архивах. Оставь около 16 ГБ там, где будут
храниться данные виртуалки. По умолчанию ей выделяется 6 ГиБ оперативной
памяти. Компьютеру нужен интернет для скачивания оригинальной прошивки
Android 17 с серверов Google.

## Linux x86-64

Нужны графический рабочий стол, Python 3.11 или новее, GTK 3, OpenGL и
драйвер Vulkan. В Ubuntu 24.04 установи зависимости.

```sh
sudo apt update
sudo apt install python3 python3-gi gir1.2-gtk-3.0 libgl1 libegl1 libvulkan1
```

Если твой драйвер использует Mesa, установи также `mesa-vulkan-drivers`.
Распакуй архив, открой терминал в папке `Pixel11-Lab` и запусти команды
от обычного пользователя.

```sh
bash start-pixel11.sh --check
bash start-pixel11.sh
```

## Windows x86-64

Нужна Windows 11 или Windows 10 сборки 19044 и выше. Виртуалка запускается
в Ubuntu 24.04 или новее через WSL 2, а WSLg выводит окно на рабочий стол
Windows. Запуск этого релиза на Windows пока не проверялся целиком.
[Настройка WSLg](https://learn.microsoft.com/en-us/windows/wsl/tutorials/gui-apps)

Если Ubuntu ещё не установлена, открой PowerShell от имени администратора
и выполни команду.

```powershell
wsl --install -d Ubuntu-24.04
```

Перезагрузи Windows, если появится запрос. Открой Ubuntu из меню «Пуск»
и создай пользователя Linux. Если Ubuntu уже стоит, выполни в PowerShell
`wsl --list --verbose` и проверь, что в столбце `VERSION` стоит `2`.
Запомни имя из столбца `NAME`. Для перехода с WSL 1 выполни
`wsl --set-version Ubuntu-24.04 2`, подставив это имя.
[Установка Ubuntu в WSL](https://ubuntu.com/wsl/docs/stable/howto/install-ubuntu-wsl2/)

В терминале Ubuntu установи зависимости.

```sh
sudo apt update
sudo apt install python3 python3-gi gir1.2-gtk-3.0 libgl1 libegl1 libvulkan1 mesa-vulkan-drivers
```

Распакуй ZIP целиком в Проводнике. Если дистрибутив называется `Ubuntu`,
открой `Start Pixel 11.cmd` двойным щелчком. Если название другое, открой
распакованную папку `Pixel11-Lab` в Проводнике, введи `powershell` в
адресную строку и нажми Enter. Выполни обе строки, подставив точное имя
из `wsl --list --verbose`.

```powershell
$env:PIXEL11_DISTRO = 'Ubuntu-24.04'
& '.\Start Pixel 11.cmd'
```

Из этой же папки можно проверить зависимости без скачивания прошивки.
При необходимости замени `Ubuntu-24.04` на имя своего дистрибутива.

```powershell
wsl --distribution Ubuntu-24.04 --exec bash ./start-pixel11.sh --check
```

## Интернет в Android

По умолчанию виртуалка запускается офлайн. Чтобы подключить виртуальный
Ethernet, останови её и выполни команду в папке с распакованным архивом.

```sh
bash start-pixel11.sh --internet
```

В Windows запусти команду из той же папки в PowerShell. Если имя Ubuntu
отличается от `Ubuntu`, задай `PIXEL11_DISTRO`, как показано выше.

```powershell
& '.\Start Pixel 11.cmd' -Internet
```

Android получит настройки сети автоматически. QEMU использует подключение
компьютера, в том числе если сам компьютер подключён по Wi-Fi.

## Первый запуск

1. Оставь терминал запуска открытым. Подготовка прошивки и загрузка
   Android могут занять несколько минут. Лаунчер скачивает и сохраняет
   части прошивки по мере чтения.
2. Щелчок мышью работает как касание, перетаскивание как свайп. Выбери
   язык и регион. Копирование данных с другого телефона можно пропустить.
3. Если запустил виртуалку офлайн, на экране Wi-Fi выбери **Set up offline**
   («Настроить офлайн»), затем **Continue** («Продолжить»).
4. Закончи настройку по подсказкам Android. На главном экране проведи
   мышью снизу вверх, чтобы открыть список приложений и найти «Настройки».

Если при первом запуске появится окно об ошибке Pixel Display Services,
закрой его, чтобы вернуться к настройке Pixel.

## Как остановить и запустить снова

Нажми **Ctrl+C** в терминале запуска. Закрытие окна телефона оставляет
Android запущенным. Чтобы снова открыть окно, останови виртуалку и запусти
её той же командой.

По умолчанию диск `data.qcow2` и кэш хранятся в `~/.local/share/pixel11-lab`.
Если задана переменная `XDG_DATA_HOME`, используется `$XDG_DATA_HOME/pixel11-lab`.
В Windows это папка внутри Ubuntu. При повторном запуске используются тот
же диск и настройки Android.

Параметр `--cache-dir /путь/к/кэшу` позволяет держать кэш скачанной прошивки
на другой файловой системе. Это полезно, если диск Android лежит на RAM-диске
с квотой. Оставь место для приложений там, где хранится `data.qcow2`.

## Если не запускается

- Начни с `--check`. При ошибке **No graphical display found** в Windows
  проверь, что Ubuntu работает в WSL 2 и WSLg доступен. [Настройка WSLg](https://learn.microsoft.com/en-us/windows/wsl/tutorials/gui-apps)
- При ошибке Vulkan проверь драйвер видеокарты. В Ubuntu с Mesa проверь,
  установлен ли `mesa-vulkan-drivers`.
- Если Android остановился при загрузке, сохрани вывод терминала и файлы
  `boot.log`, `boot.qemu.txt` и `disk.log`, если они есть. Путь к журналу
  выводится в терминале запуска.
